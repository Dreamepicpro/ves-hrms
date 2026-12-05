"""Quick check on a few specific tables and edge cases."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def show(db, tables):
    with open(os.path.join(HERE, f"_schema_{db.lower()}.json"), encoding="utf-8") as f:
        d = json.load(f)
    rc = d["row_counts"]
    for t in tables:
        if t in d["tables"]:
            cnt = rc.get(t, "?")
            print(f"\n[{db}.{t}] rowcount={cnt}")
            for c in sorted(d["tables"][t], key=lambda c: c["pos"]):
                ml = f"({c['max_len']})" if c["max_len"] not in (None, -1) else ""
                print(f"  {c['column']:30} {c['type']}{ml:<10} null={c['nullable']}")
        else:
            print(f"\n[{db}.{t}] NOT FOUND")


show("eHR", ["Designation", "Eview", "Employee", "EmployeeCompany", "EAddress", "EProofNos"])
show("ves_hrms", ["departments", "designations", "divisions", "blood_groups", "holidays", "audit_logs"])

# Find employees in Eview by EmpNo to confirm linkage
print("\n--- Looking up first 5 ves_hrms.users.employee_id values to understand format ---")
import pyodbc
c = pyodbc.connect("DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=ves_hrms;UID=sa;PWD=Ehr@123;")
cur = c.cursor()
cur.execute("SELECT TOP 5 employee_id, username, full_name, role FROM users")
for r in cur.fetchall():
    print(f"  {r}")

print("\n--- Eview key fields for first 5 employees ---")
c2 = pyodbc.connect("DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;")
cur = c2.cursor()
cur.execute("SELECT TOP 5 nEmp_id, vEmpNo, vFirstName, nDept_id, nDesig_id, nDiv_id, nCat_id, nSid, Live FROM Eview")
for r in cur.fetchall():
    print(f"  {r}")

print("\n--- Department names + Live status ---")
cur.execute("SELECT nDept_id, vDepartment, Live FROM Department ORDER BY nDept_id")
for r in cur.fetchall():
    print(f"  {r}")

print("\n--- Category names + Live status ---")
cur.execute("SELECT nCat_id, vCategory, Live FROM Category ORDER BY nCat_id")
for r in cur.fetchall():
    print(f"  {r}")

print("\n--- Division names + Live status ---")
cur.execute("SELECT nDivision_id, vDivision, nDept_id, Live FROM Division ORDER BY nDivision_id")
for r in cur.fetchall():
    print(f"  {r}")

print("\n--- Shift names + Live status ---")
cur.execute("SELECT nShift_id, vShift, vSrtName, Live FROM Shift ORDER BY nShift_id")
for r in cur.fetchall():
    print(f"  {r}")

print("\n--- Designation count + sample ---")
cur.execute("SELECT COUNT(*) FROM Designation")
print(f"  Designation count: {cur.fetchone()[0]}")
cur.execute("SELECT TOP 5 nDesig_id, vDesignation, Live FROM Designation")
for r in cur.fetchall():
    print(f"  {r}")

# Designation column shape
cur.execute("""
    SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, IS_NULLABLE
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME='Designation' ORDER BY ORDINAL_POSITION
""")
print("\n--- Designation columns ---")
for r in cur.fetchall():
    print(f"  {r}")

# Eview key columns for the rename pipeline
print("\n--- Eview link columns ---")
cur.execute("""
    SELECT COLUMN_NAME, DATA_TYPE
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME='Eview' AND (COLUMN_NAME LIKE 'n%_id' OR COLUMN_NAME='vEmpNo' OR COLUMN_NAME='Live' OR COLUMN_NAME='nSid')
    ORDER BY ORDINAL_POSITION
""")
for r in cur.fetchall():
    print(f"  {r}")

# Confirm number of Eview rows currently Live
cur.execute("SELECT COUNT(*) FROM Eview WHERE Live = 1")
print(f"\n  Eview Live=1 count: {cur.fetchone()[0]}")
cur.execute("SELECT COUNT(*) FROM Eview")
print(f"  Eview total count: {cur.fetchone()[0]}")
cur.execute("SELECT COUNT(*) FROM Employee")
print(f"  Employee total count: {cur.fetchone()[0]}")

# Check overlap with Excel roster
EMPS = [
    "1034","3097","3293","4161","4357","101","102","103","104","1006","3321","1015",
    "4123","4219","4222","4413","1013","1044","3244","1001","1004","1008","1009",
    "1011","1012","1030","1031","3018","3024","3062","3081","3183","3230","3268",
    "3308","4208","4368","3007","3011","3015","3025","3036","3038","3048","3050",
    "3051","3053","3058","3067","3134","3141","3171","3199","3202","3247","3254",
    "3255","3258","4016",
]
placeholders = ",".join(f"'{e}'" for e in EMPS)
cur.execute(f"SELECT COUNT(*) FROM Eview WHERE vEmpNo IN ({placeholders})")
print(f"\n  Eview rows matching first 59 Excel EmpNos: {cur.fetchone()[0]}")

c.close()
c2.close()
