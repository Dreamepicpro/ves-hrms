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

# Get all shifts from eHR Shift_Master
cursor.execute("SELECT id, name, hours, nOTAft FROM Shift_Master ORDER BY id")

print("=== eHR Shift Master (ID to Name mapping) ===")
print(f"{'ID':<5} | {'Shift Name':<30} | {'Hours':<8} | {'OT After (mins)':<15}")
print("-" * 70)
for row in cursor.fetchall():
    print(f"{row[0]:<5} | {row[1]:<30} | {row[2]:<8} | {row[3]:<15}")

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

print("\n=== Employees with Shifts Assigned ===")
print(f"{'Employee ID':<12} | {'Name':<25} | {'Shift ID':<10}")
print("-" * 55)
for row in cursor.fetchall():
    print(f"{row[0]:<12} | {row[1]:<25} | {row[2]:<10}")

conn_hrms.close()
