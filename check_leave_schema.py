from engine.Db_connection import get_db_connection

conn = get_db_connection()
if not conn:
    print("Failed to connect to database")
    exit(1)

cursor = conn.cursor()

# Check leave_applications table
print("=== LEAVE_APPLICATIONS TABLE SCHEMA ===")
cursor.execute("""
    SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'leave_applications'
    ORDER BY ORDINAL_POSITION
""")
columns = cursor.fetchall()
if columns:
    for col in columns:
        print(f"  {col['COLUMN_NAME']}: {col['DATA_TYPE']} (nullable: {col['IS_NULLABLE']})")
else:
    print("  Table not found or has no columns!")

# Check leave_balances table
print("\n=== LEAVE_BALANCES TABLE SCHEMA ===")
cursor.execute("""
    SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'leave_balances'
    ORDER BY ORDINAL_POSITION
""")
columns = cursor.fetchall()
if columns:
    for col in columns:
        print(f"  {col['COLUMN_NAME']}: {col['DATA_TYPE']} (nullable: {col['IS_NULLABLE']})")
else:
    print("  Table not found or has no columns!")

# Check sample data
print("\n=== SAMPLE LEAVE APPLICATION ===")
try:
    cursor.execute("SELECT TOP 1 * FROM leave_applications")
    row = cursor.fetchone()
    if row:
        for key in row.keys():
            print(f"  {key}: {row[key]}")
    else:
        print("  No records found")
except Exception as e:
    print(f"  Error: {e}")

conn.close()
