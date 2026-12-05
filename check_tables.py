import pyodbc

conn = pyodbc.connect('DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;')
cursor = conn.cursor()

# Check for our needed tables
target_tables = ['Employee', 'Department', 'Division', 'BloodGroup', 'EAddress', 'ESalary', 'EmployeeCompany', 'Eview']

cursor.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME")
all_tables = [row[0] for row in cursor.fetchall()]

print("\nChecking for required tables in eHR database:")
print("=" * 60)
for table in target_tables:
    if table in all_tables:
        print(f"  [FOUND] {table}")
    else:
        print(f"  [MISSING] {table}")

print("\n\nAll tables in eHR database:")
print("=" * 60)
for table in all_tables:
    print(f"  - {table}")
