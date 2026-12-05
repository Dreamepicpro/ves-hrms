from engine.Db_connection import get_db_connection, get_checkinout_db_connection, get_punch_table_name

conn = get_db_connection()
cursor = conn.cursor()

# Check if employee 4275 exists 
print("Checking for employee_id = '4275' in users table:")
cursor.execute("SELECT id, employee_id, full_name, department, employee_category FROM users WHERE employee_id = '4275'")
emp = cursor.fetchone()
if emp:
    print(f"  FOUND: id={emp['id']}, employee_id={emp['employee_id']}, name={emp['full_name']}")
    print(f"         department={emp['department']}, category={emp['employee_category']}")
else:
    # Try with LIKE
    cursor.execute("SELECT id, employee_id, full_name FROM users WHERE employee_id LIKE '%4275%'")
    matches = cursor.fetchall()
    if matches:
        print(f"  Found {len(matches)} similar matches:")
        for m in matches:
            print(f"    id={m['id']}, employee_id={m['employee_id']}, name={m['full_name']}")
    else:
        print("  NOT FOUND - employee_id '4275' does not exist in users table!")

# Check how many numeric employee_ids we have
print("\n\nSample of numeric employee_ids from users table:")
cursor.execute("SELECT employee_id, full_name FROM users WHERE ISNUMERIC(employee_id) = 1 ORDER BY employee_id")
rows = cursor.fetchall()
print(f"  Found {len(rows)} employees with numeric IDs")
for r in rows[:10]:
    print(f"    employee_id={r['employee_id']}, name={r['full_name']}")

# Get sample UserIds from punch DB
punch_conn = get_checkinout_db_connection()
punch_cursor = punch_conn.cursor()
table = get_punch_table_name()

# Different syntax approach
print(f"\n\nSample UserIds from punch DB ({table}):")
punch_cursor.execute(f"SELECT TOP 10 UserId FROM (SELECT UserId, ROW_NUMBER() OVER (PARTITION BY UserId ORDER BY LogDate DESC) as rn FROM [{table}]) x WHERE rn = 1")
userids = punch_cursor.fetchall()
for u in userids:
    print(f"  UserId: {u['UserId']}")

# Check cross-match
print("\n\nChecking cross-match between HR employees and punch records:")
for r in rows[:5]:
    emp_id = r['employee_id']
    punch_cursor.execute(f"SELECT COUNT(*) as cnt FROM [{table}] WHERE UserId = ?", (str(emp_id),))
    cnt = punch_cursor.fetchone()['cnt']
    print(f"  employee_id={emp_id}: {cnt} punch records")

conn.close()
punch_conn.close()
