"""Check employee ID mapping between ves_hrms and eHR databases"""
from engine.Db_connection import get_db_connection, get_ehr_db_connection

# Check local DB employee
conn = get_db_connection()
cursor = conn.cursor()

print("=== LOCAL DB: Employee 5360 ===")
cursor.execute("SELECT employee_id, full_name, employee_category, shift FROM users WHERE employee_id='5360'")
row = cursor.fetchone()
print(f"  {dict(row) if row else 'NOT FOUND'}")

print("\n=== LOCAL DB: Employee 1001 ===")
cursor.execute("SELECT employee_id, full_name, employee_category, shift FROM users WHERE employee_id='1001'")
row = cursor.fetchone()
print(f"  {dict(row) if row else 'NOT FOUND'}")
conn.close()

# Check eHR DB mapping
ehr_conn = get_ehr_db_connection()
ehr_cursor = ehr_conn.cursor()

print("\n=== eHR: Employee by nEmp_id=5360 ===")
ehr_cursor.execute("SELECT nEmp_id, vEmpNo, nEmpNo, vName, nSid FROM Employee WHERE nEmp_id=5360")
row = ehr_cursor.fetchone()
print(f"  {dict(row) if row else 'NOT FOUND'}")

print("\n=== eHR: Employee by vEmpNo='5360' ===")
ehr_cursor.execute("SELECT nEmp_id, vEmpNo, nEmpNo, vName, nSid FROM Employee WHERE vEmpNo='5360'")
row = ehr_cursor.fetchone()
print(f"  {dict(row) if row else 'NOT FOUND'}")

print("\n=== eHR: Employee by nEmpNo=5360 ===")
ehr_cursor.execute("SELECT nEmp_id, vEmpNo, nEmpNo, vName, nSid FROM Employee WHERE nEmpNo=5360")
row = ehr_cursor.fetchone()
print(f"  {dict(row) if row else 'NOT FOUND'}")

print("\n=== eHR: Employee 1001 mapping ===")
ehr_cursor.execute("SELECT nEmp_id, vEmpNo, nEmpNo, vName, nSid FROM Employee WHERE vEmpNo='1001'")
row = ehr_cursor.fetchone()
print(f"  By vEmpNo: {dict(row) if row else 'NOT FOUND'}")

ehr_cursor.execute("SELECT nEmp_id, vEmpNo, nEmpNo, vName, nSid FROM Employee WHERE nEmpNo=1001")
row = ehr_cursor.fetchone()
print(f"  By nEmpNo: {dict(row) if row else 'NOT FOUND'}")

ehr_cursor.execute("SELECT nEmp_id, vEmpNo, nEmpNo, vName, nSid FROM Employee WHERE nEmp_id=1001")
row = ehr_cursor.fetchone()
print(f"  By nEmp_id: {dict(row) if row else 'NOT FOUND'}")

print("\n=== eHR: Eview 1001 mapping ===")
ehr_cursor.execute("SELECT nEmp_id, vEmpNo, nEmpNo, vName, nSid, vCategory, nCat_id FROM Eview WHERE vEmpNo='1001'")
row = ehr_cursor.fetchone()
print(f"  By vEmpNo: {dict(row) if row else 'NOT FOUND'}")

print("\n=== eHR: Max nEmpNo and nEmp_id ===")
ehr_cursor.execute("SELECT MAX(nEmpNo) as max_empno, MAX(nEmp_id) as max_empid, COUNT(*) as total FROM Employee WHERE Live=1")
row = ehr_cursor.fetchone()
print(f"  {dict(row)}")

print("\n=== eHR: Sample employees with high emp numbers ===")
ehr_cursor.execute("SELECT TOP 5 nEmp_id, vEmpNo, nEmpNo, vName, nSid FROM Employee WHERE Live=1 ORDER BY nEmpNo DESC")
rows = ehr_cursor.fetchall()
for r in rows:
    print(f"  {dict(r)}")

ehr_conn.close()
print("\nDone!")
