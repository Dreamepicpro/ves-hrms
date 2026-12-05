"""Find actual master table names and check if Eview is a VIEW or TABLE."""
import pyodbc

c = pyodbc.connect("DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;")
cur = c.cursor()

print("--- Eview: VIEW or TABLE? ---")
cur.execute(
    """
    SELECT TABLE_TYPE FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_NAME = 'Eview'
    """
)
print(f"  {cur.fetchone()}")

print("\n--- Find designation-related tables ---")
cur.execute(
    """
    SELECT TABLE_NAME, TABLE_TYPE
    FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_NAME LIKE '%esig%' OR TABLE_NAME LIKE '%role%' OR TABLE_NAME LIKE '%title%'
    ORDER BY TABLE_NAME
    """
)
for r in cur.fetchall():
    print(f"  {r}")

print("\n--- Find shift-related tables ---")
cur.execute(
    """
    SELECT TABLE_NAME, TABLE_TYPE FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_NAME LIKE '%hift%' ORDER BY TABLE_NAME
    """
)
for r in cur.fetchall():
    print(f"  {r}")

print("\n--- Eview: TOP 5 actual rows for kept-roster check ---")
cur.execute(
    "SELECT TOP 5 nEmp_id, vEmpNo, vName, nDept_id, vDepartment, nDesig_id, "
    "vDesignation, nDivision_id, vDivision, nCat_id, vCategory, nSid, Live FROM Eview"
)
for r in cur.fetchall():
    print(f"  {r}")

print("\n--- Department/Category/Division/Shift current values ---")
for tbl, idcol, namecol in [
    ("Department", "nDept_id", "vDepartment"),
    ("Category", "nCat_id", "vCategory"),
    ("Division", "nDivision_id", "vDivision"),
    ("Shift", "nShift_id", "vShift"),
]:
    print(f"\n  --- {tbl} ---")
    cur.execute(
        f"SELECT {idcol}, {namecol}, Live FROM {tbl} ORDER BY {idcol}"
    )
    for r in cur.fetchall():
        print(f"    {r}")

print("\n--- Tables containing column nDesig_id (to find designation master) ---")
cur.execute(
    """
    SELECT TABLE_NAME FROM INFORMATION_SCHEMA.COLUMNS
    WHERE COLUMN_NAME = 'nDesig_id' OR COLUMN_NAME = 'nDesignation_id'
    GROUP BY TABLE_NAME ORDER BY TABLE_NAME
    """
)
for r in cur.fetchall():
    print(f"  {r}")

# Check if there's a master table with vDesignation as primary text column
print("\n--- Tables with vDesignation column ---")
cur.execute(
    """
    SELECT TABLE_NAME FROM INFORMATION_SCHEMA.COLUMNS
    WHERE COLUMN_NAME = 'vDesignation' GROUP BY TABLE_NAME
    """
)
for r in cur.fetchall():
    print(f"  {r}")

# Final: list ves_hrms.users.role distribution
print("\n--- ves_hrms.users role distribution ---")
c2 = pyodbc.connect("DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=ves_hrms;UID=sa;PWD=Ehr@123;")
cur2 = c2.cursor()
cur2.execute("SELECT role, COUNT(*) FROM users GROUP BY role")
for r in cur2.fetchall():
    print(f"  {r}")

# Sample Employee user records
print("\n--- ves_hrms.users where role='Employee' (first 5) ---")
cur2.execute("SELECT TOP 5 employee_id, username, full_name, role, department, designation_id FROM users WHERE role='Employee'")
for r in cur2.fetchall():
    print(f"  {r}")

c.close()
c2.close()
