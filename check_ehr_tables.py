"""Quick script to check eHR database tables and schema"""
from engine.Db_connection import get_ehr_db_connection

conn = get_ehr_db_connection()
if not conn:
    print("ERROR: Could not connect to eHR database")
    exit(1)

cursor = conn.cursor()

# List all tables
print("=== ALL TABLES IN eHR DATABASE ===")
cursor.execute("SELECT TABLE_NAME, TABLE_TYPE FROM INFORMATION_SCHEMA.TABLES ORDER BY TABLE_NAME")
tables = cursor.fetchall()
for t in tables:
    print(f"  {dict(t)}")

# Check Employee table columns
print("\n=== EMPLOYEE TABLE COLUMNS ===")
try:
    cursor.execute("SELECT TOP 1 * FROM Employee")
    if cursor.description:
        cols = [col[0] for col in cursor._cursor.description]
        print(f"  Columns: {cols}")
    row = cursor.fetchone()
    if row:
        print(f"  Sample row: {dict(row)}")
except Exception as e:
    print(f"  Error: {e}")

# Check Eview columns
print("\n=== EVIEW TABLE/VIEW COLUMNS ===")
try:
    cursor.execute("SELECT TOP 1 * FROM Eview")
    if cursor.description:
        cols = [col[0] for col in cursor._cursor.description]
        print(f"  Columns: {cols}")
    row = cursor.fetchone()
    if row:
        print(f"  Sample row: {dict(row)}")
except Exception as e:
    print(f"  Error: {e}")

# Check Shift table
print("\n=== SHIFT TABLE COLUMNS ===")
try:
    cursor.execute("SELECT TOP 3 * FROM Shift")
    if cursor.description:
        cols = [col[0] for col in cursor._cursor.description]
        print(f"  Columns: {cols}")
    rows = cursor.fetchall()
    for r in rows:
        print(f"  Row: {dict(r)}")
except Exception as e:
    print(f"  Error: {e}")

# Check Category table
print("\n=== CATEGORY TABLE COLUMNS ===")
try:
    cursor.execute("SELECT TOP 5 * FROM Category")
    if cursor.description:
        cols = [col[0] for col in cursor._cursor.description]
        print(f"  Columns: {cols}")
    rows = cursor.fetchall()
    for r in rows:
        print(f"  Row: {dict(r)}")
except Exception as e:
    print(f"  Error: {e}")

# Check employee 5360 specifically
print("\n=== EMPLOYEE 5360 DATA ===")
try:
    cursor.execute("SELECT * FROM Eview WHERE nEmp_id = 5360")
    row = cursor.fetchone()
    if row:
        print(f"  Eview data: {dict(row)}")
    else:
        print("  NOT FOUND in Eview")
except Exception as e:
    print(f"  Error: {e}")

try:
    cursor.execute("SELECT * FROM Employee WHERE nEmp_id = 5360")
    row = cursor.fetchone()
    if row:
        print(f"  Employee data: {dict(row)}")
    else:
        print("  NOT FOUND in Employee table")
except Exception as e:
    print(f"  Error: {e}")

conn.close()
print("\nDone!")
