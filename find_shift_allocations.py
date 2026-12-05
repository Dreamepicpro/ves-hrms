import pyodbc

# Check ves_hrms for any shift-related tables
conn_hrms = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=ves_hrms;'
    'UID=sa;'
    'PWD=Ehr@123;'
    'Trusted_Connection=yes;'
    'TrustServerCertificate=yes;',
    autocommit=True
)

cursor = conn_hrms.cursor()
cursor.execute("""
    SELECT TABLE_NAME 
    FROM INFORMATION_SCHEMA.TABLES 
    WHERE TABLE_NAME LIKE '%shift%' OR TABLE_NAME LIKE '%Shift%'
""")

print("=== Shift-related tables in ves_hrms ===")
for row in cursor.fetchall():
    print(f"  - {row[0]}")

conn_hrms.close()

# Check eHR database for allocated shifts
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

# Check AllocatedShifts or EmpShifts tables
print("\n=== Checking eHR AllocatedShifts table for test employees ===")
try:
    cursor.execute("""
        SELECT TOP 5 * 
        FROM AllocatedShifts 
        WHERE vMachineId IN ('4291', '5303', '4052', '4023')
    """)
    columns = [desc[0] for desc in cursor.description]
    print(f"Columns: {columns}")
    rows = cursor.fetchall()
    for row in rows:
        print(f"  {dict(zip(columns, row))}")
except Exception as e:
    print(f"  Error: {e}")

print("\n=== Checking eHR EmpShifts table for test employees ===")
try:
    cursor.execute("""
        SELECT TOP 5 * 
        FROM EmpShifts 
        WHERE vMachineId IN ('4291', '5303', '4052', '4023')
    """)
    columns = [desc[0] for desc in cursor.description]
    print(f"Columns: {columns}")
    rows = cursor.fetchall()
    for row in rows:
        print(f"  {dict(zip(columns, row))}")
except Exception as e:
    print(f"  Error: {e}")

conn_ehr.close()
