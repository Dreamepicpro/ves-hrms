import pyodbc

# Connect to eHR database
conn_ehr = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=eHR;'
    'UID=sa;'
    'PWD=Ehr@123;'
    'Trusted_Connection=yes;'
    'TrustServerCertificate=yes;',
    autocommit=True
)

cursor = conn_ehr.cursor()

# Find tables with 'shift' in the name
cursor.execute("""
    SELECT TABLE_NAME 
    FROM INFORMATION_SCHEMA.TABLES 
    WHERE TABLE_NAME LIKE '%shift%' OR TABLE_NAME LIKE '%Shift%'
""")

print("=== Tables with 'shift' in name ===")
for row in cursor.fetchall():
    print(f"  - {row[0]}")

# Try common table names
possible_tables = ['Shifts', 'shift', 'ShiftMaster', 'shift_master', 'tblShift', 'tbl_shift']
print("\n=== Trying common shift table names ===")
for table in possible_tables:
    try:
        cursor.execute(f"SELECT TOP 3 * FROM {table}")
        print(f"\n✓ Found table: {table}")
        print(f"Columns: {[desc[0] for desc in cursor.description]}")
        rows = cursor.fetchall()
        for row in rows[:3]:
            print(f"  {row}")
        break
    except Exception as e:
        pass

conn_ehr.close()
