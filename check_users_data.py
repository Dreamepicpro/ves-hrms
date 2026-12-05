"""Check users table in ves_hrms database for employee_category and shift data"""
from engine.Db_connection import get_db_connection

conn = get_db_connection()
if not conn:
    print("ERROR: Could not connect to ves_hrms database")
    exit(1)

cursor = conn.cursor()

# Check users table columns
print("=== USERS TABLE COLUMNS ===")
cursor.execute("SELECT TOP 1 * FROM users WHERE role='Employee'")
if cursor.description:
    cols = [col[0] for col in cursor._cursor.description]
    print(f"  Columns: {cols}")
row = cursor.fetchone()
if row:
    print(f"  Sample: {dict(row)}")

# Check employee_category values
print("\n=== EMPLOYEE CATEGORY VALUES ===")
cursor.execute("SELECT employee_category, COUNT(*) as cnt FROM users WHERE role='Employee' GROUP BY employee_category")
rows = cursor.fetchall()
for r in rows:
    print(f"  Category: '{r['employee_category']}' -> Count: {r['cnt']}")

# Check shift values
print("\n=== SHIFT VALUES ===")
cursor.execute("SELECT shift, COUNT(*) as cnt FROM users WHERE role='Employee' GROUP BY shift")
rows = cursor.fetchall()
for r in rows:
    print(f"  Shift: '{r['shift']}' -> Count: {r['cnt']}")

# Check employee 5360 in users table
print("\n=== EMPLOYEE 5360 IN USERS TABLE ===")
cursor.execute("SELECT employee_id, full_name, employee_category, shift, department FROM users WHERE employee_id='5360'")
row = cursor.fetchone()
if row:
    print(f"  Found: {dict(row)}")
else:
    print("  NOT FOUND")

# Check all employee_ids to see the format
print("\n=== SAMPLE EMPLOYEE IDS ===")
cursor.execute("SELECT TOP 10 employee_id, full_name FROM users WHERE role='Employee' AND is_active=1 ORDER BY employee_id")
rows = cursor.fetchall()
for r in rows:
    print(f"  ID: '{r['employee_id']}', Name: '{r['full_name']}'")

conn.close()
print("\nDone!")
