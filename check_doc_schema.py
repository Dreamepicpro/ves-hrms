"""Check users table schema and employee_documents table"""
from engine.Db_connection import get_db_connection

conn = get_db_connection()
cur = conn.cursor()

print("=== USERS TABLE COLUMNS ===")
cur.execute("SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='users' ORDER BY ORDINAL_POSITION")
for row in cur.fetchall():
    print(f"  {row['COLUMN_NAME']}: {row['DATA_TYPE']}")

print("\n=== EMPLOYEE_DOCUMENTS TABLE ===")
cur.execute("SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME='employee_documents'")
if cur.fetchone():
    print("  Table exists!")
    cur.execute("SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='employee_documents'")
    for row in cur.fetchall():
        print(f"  {row['COLUMN_NAME']}: {row['DATA_TYPE']}")
else:
    print("  Table does NOT exist - needs to be created")

conn.close()
print("\n=== DONE ===")
