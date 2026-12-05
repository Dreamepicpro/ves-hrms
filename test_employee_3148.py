from engine.Db_connection import get_db_connection

conn = get_db_connection()
if not conn:
    print("Failed to connect to database")
    exit(1)

cursor = conn.cursor()

# Check employee 3148
employee_id = 3148
print(f"\n=== CHECKING EMPLOYEE {employee_id} ===")
cursor.execute("SELECT * FROM users WHERE employee_id = ?", (employee_id,))
employee = cursor.fetchone()

if employee:
    print(f"Employee ID: {employee.get('employee_id', 'N/A')}")
    print(f"Full Name: {employee.get('full_name', 'N/A')}")
    print(f"Username: {employee.get('username', 'N/A')}")
    print(f"Email: {employee.get('email', 'N/A')}")
    print(f"Password Hash: {'SET' if employee.get('password_hash') else 'NULL'}")
    print(f"Role: {employee.get('role', 'N/A')}")
    print(f"Is Active: {employee.get('is_active', 'N/A')}")
    print(f"Account Status: {employee.get('account_status', 'N/A')}")
    
    # Test the COUNT query that was failing
    print(f"\n=== TESTING COUNT QUERY ===")
    full_name = employee['full_name'] or ''
    name_parts = full_name.lower().strip().split()
    if len(name_parts) >= 2:
        generated_username = f"{name_parts[0]}.{name_parts[-1]}"
    else:
        generated_username = f"emp{employee_id}"
    
    print(f"Generated username would be: {generated_username}")
    
    cursor.execute("SELECT COUNT(*) as count FROM users WHERE username = ?", (generated_username,))
    result = cursor.fetchone()
    print(f"COUNT query result type: {type(result)}")
    print(f"COUNT query result: {result}")
    print(f"Accessing ['count']: {result['count']}")
    
else:
    print(f"Employee {employee_id} not found")

conn.close()
print("\n✅ All queries executed successfully!")
