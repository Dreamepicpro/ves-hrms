from engine.Db_connection import get_checkinout_db_connection, get_punch_table_name

conn = get_checkinout_db_connection()
cursor = conn.cursor()
table = get_punch_table_name()

# Check a specific employee
test_employee = '4275'
cursor.execute(f"SELECT TOP 5 UserId, LogDate, Direction FROM [{table}] WHERE UserId = ? ORDER BY LogDate DESC", (test_employee,))
rows = cursor.fetchall()
print(f"Records for employee {test_employee}:")
if rows:
    for r in rows:
        print(f"  UserId: {r['UserId']}, LogDate: {r['LogDate']}, Direction: {r['Direction']}")
else:
    print("  No records found for this employee")
    
# Check a random employee that has records
print("\n\nChecking distinct UserIds in the table:")
cursor.execute(f"SELECT TOP 10 DISTINCT UserId FROM [{table}]")
users = cursor.fetchall()
for u in users:
    print(f"  UserId: {u['UserId']}")

conn.close()
