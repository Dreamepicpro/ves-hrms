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
    SELECT employee_id, full_name, shift 
    FROM users 
    WHERE employee_id IN ('3148', '1012', '4275', '4258', '4312', '3303', '4059', '5333', '5166')
    ORDER BY employee_id
""")

print("Employee ID | Name | Shift Value")
print("-" * 70)
for row in cursor.fetchall():
    shift_val = row[2] if row[2] is not None else "NULL"
    print(f"{row[0]:12} | {row[1]:20} | {shift_val}")

conn.close()
