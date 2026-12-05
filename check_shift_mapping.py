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

# Get shift data from Shift table
cursor.execute("SELECT * FROM Shift ORDER BY id")
columns = [desc[0] for desc in cursor.description]
print(f"=== eHR Shift Table ===")
print(f"Columns: {', '.join(columns)}")
print("\nData:")
for row in cursor.fetchall():
    print(f"  {dict(zip(columns, row))}")

conn_ehr.close()

# Now check which employees have which shift IDs in ves_hrms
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
    SELECT employee_id, full_name, shift 
    FROM users 
    WHERE shift IS NOT NULL AND is_active = 1
    ORDER BY shift, employee_id
""")

print("\n=== Employees with Shifts (ves_hrms.users table) ===")
print(f"{'Employee ID':<12} | {'Name':<25} | {'Shift ID in DB':<15}")
print("-" * 60)
for row in cursor.fetchall():
    print(f"{row[0]:<12} | {row[1]:<25} | {row[2]:<15}")

conn_hrms.close()
