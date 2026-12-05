import pyodbc

conn = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=ves_hrms;'
    'UID=sa;'
    'PWD=Ehr@123;'
)
cursor = conn.cursor()

print("=" * 60)
print("VES_HRMS DATABASE STATUS")
print("=" * 60)

# Get all tables
cursor.execute("""
    SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES 
    WHERE TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME
""")
tables = [r[0] for r in cursor.fetchall()]
print(f"\nTotal Tables: {len(tables)}")
print("-" * 40)

# Get row counts for each table
for table in tables:
    cursor.execute(f"SELECT COUNT(*) FROM [{table}]")
    count = cursor.fetchone()[0]
    print(f"  {table:30} : {count:,} rows")

print("\n" + "=" * 60)
print("USERS TABLE COLUMNS")
print("=" * 60)
cursor.execute("""
    SELECT COLUMN_NAME, DATA_TYPE 
    FROM INFORMATION_SCHEMA.COLUMNS 
    WHERE TABLE_NAME = 'users'
    ORDER BY ORDINAL_POSITION
""")
for col, dtype in cursor.fetchall():
    print(f"  {col:35} {dtype}")

conn.close()
