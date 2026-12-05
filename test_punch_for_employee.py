"""Test punch records API for an employee with known punch data"""
from engine.Db_connection import get_db_connection, get_checkinout_db_connection, get_punch_table_name

print("=== Testing Punch Records for Employee with Data ===\n")

# Get an employee who HAS punch records (e.g., employee 1002 has 92 records)
test_employee_id = '1002'

# Check HR database for this employee
hr_conn = get_db_connection()
hr_cursor = hr_conn.cursor()
hr_cursor.execute("""
    SELECT employee_id, full_name, username, department 
    FROM users WHERE employee_id = ?
""", (test_employee_id,))
emp = hr_cursor.fetchone()
hr_conn.close()

if emp:
    print(f"[OK] Employee found in HR database:")
    print(f"  ID: {emp['employee_id']}")
    print(f"  Name: {emp['full_name']}")
    print(f"  Username: {emp['username']}")
    print(f"  Department: {emp.get('department', 'N/A')}")
else:
    print(f"[X] Employee {test_employee_id} not found in HR database")
    exit(1)

# Check punch records
punch_conn = get_checkinout_db_connection()
punch_cursor = punch_conn.cursor()
table_name = get_punch_table_name()

print(f"\n=== Punch Records from {table_name} ===")

punch_cursor.execute(f"""
    SELECT TOP 5 UserId, LogDate, Direction
    FROM [{table_name}]
    WHERE UserId = ?
    ORDER BY LogDate DESC
""", (test_employee_id,))

rows = punch_cursor.fetchall()
print(f"Found {len(rows)} records (showing 5 most recent):\n")

for row in rows:
    print(f"  UserId: {row['UserId']}, LogDate: {row['LogDate']}, Direction: {row['Direction']}")

punch_conn.close()

print("\n=== CONCLUSION ===")
print("If you see records above, the API should work.")
print(f"To test, login as: {emp['username']} and check Track Attendance tab.")
