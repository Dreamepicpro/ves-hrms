import pyodbc

conn = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=ves_hrms;'
    'UID=sa;'
    'PWD=Ehr@123;'
    'Trusted_Connection=yes;'
    'TrustServerCertificate=yes;',
    autocommit=True
)

cursor = conn.cursor()
cursor.execute("""
    SELECT TOP 10 employee_id, full_name, shift 
    FROM users 
    WHERE shift = '2' AND is_active = 1
    ORDER BY employee_id
""")

print("=== Employees with Shift 2 (can eat Dinner) ===")
print("Employee ID | Name")
print("-" * 50)
for row in cursor.fetchall():
    print(f"{row[0]:12} | {row[1]}")

conn.close()
