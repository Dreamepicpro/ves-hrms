from engine.Db_connection import get_db_connection

conn = get_db_connection()
if not conn:
    print("Failed to connect to database")
    exit(1)

cursor = conn.cursor()

# Get schema information for users table
cursor.execute("""
    SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE, CHARACTER_MAXIMUM_LENGTH
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'users'
    ORDER BY ORDINAL_POSITION
""")

columns = cursor.fetchall()
print("\n=== USERS TABLE SCHEMA ===")
print(f"{'Column Name':<30} {'Data Type':<20} {'Nullable':<10} {'Max Length':<12}")
print("=" * 75)
for col in columns:
    col_name = col['COLUMN_NAME']
    data_type = col['DATA_TYPE']
    nullable = col['IS_NULLABLE']
    max_len = col['CHARACTER_MAXIMUM_LENGTH'] or ''
    print(f"{col_name:<30} {data_type:<20} {nullable:<10} {str(max_len):<12}")

# Check a sample employee record
print("\n=== SAMPLE EMPLOYEE RECORD ===")
cursor.execute("SELECT TOP 1 * FROM users WHERE role = 'Employee'")
employee = cursor.fetchone()
if employee:
    print(f"Employee ID: {employee.get('employee_id', 'N/A')}")
    print(f"Full Name: {employee.get('full_name', 'N/A')}")
    print(f"Username: {employee.get('username', 'N/A')}")
    print(f"Email: {employee.get('email', 'N/A')}")
    print(f"Password Hash: {'SET' if employee.get('password_hash') else 'NULL'}")
    print(f"Role: {employee.get('role', 'N/A')}")
    print(f"\nAll columns in record:")
    for key in employee.keys():
        value = employee[key]
        if key == 'password_hash' and value:
            value = f"<hash:{len(value)} chars>"
        print(f"  {key}: {value}")
else:
    print("No employee records found")

conn.close()
