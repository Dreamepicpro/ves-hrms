from engine.Db_connection import get_db_connection, get_checkinout_db_connection, get_punch_table_name

# Get all employees from HR database
c = get_db_connection()
cu = c.cursor()
cu.execute("""
    SELECT employee_id, full_name, username, role 
    FROM users 
    WHERE employee_id IS NOT NULL 
    ORDER BY employee_id
""")
all_employees = cu.fetchall()
print(f"Total employees in HR database: {len(all_employees)}\n")

# Get employees with punch records
pc = get_checkinout_db_connection()
pcu = pc.cursor()
t = get_punch_table_name()
pcu.execute(f"""
    SELECT UserId, COUNT(*) as cnt 
    FROM [{t}] 
    GROUP BY UserId 
    ORDER BY UserId
""")
punch_records = pcu.fetchall()
punch_dict = {str(r['UserId']): r['cnt'] for r in punch_records}

print(f"Employees with punch records: {len(punch_dict)}\n")

# Categorize employees
employees_with_data = []
employees_without_data = []

for emp in all_employees:
    emp_id = str(emp['employee_id'])
    punch_count = punch_dict.get(emp_id, 0)
    
    if punch_count > 0:
        employees_with_data.append({
            'id': emp_id,
            'name': emp['full_name'],
            'username': emp['username'],
            'role': emp['role'],
            'punch_count': punch_count
        })
    else:
        employees_without_data.append({
            'id': emp_id,
            'name': emp['full_name'],
            'username': emp['username'],
            'role': emp['role']
        })

print(f"=== EMPLOYEES WITH PUNCH RECORDS ({len(employees_with_data)}) ===")
for emp in employees_with_data[:30]:  # Show first 30
    print(f"  {emp['id']:8} | {emp['name']:25} | {emp['username']:20} | {emp['punch_count']:3} records")

if len(employees_with_data) > 30:
    print(f"  ... and {len(employees_with_data) - 30} more employees")

print(f"\n=== EMPLOYEES WITHOUT PUNCH RECORDS ({len(employees_without_data)}) ===")
for emp in employees_without_data[:20]:  # Show first 20
    print(f"  {emp['id']:8} | {emp['name']:25} | {emp['username']:20}")

if len(employees_without_data) > 20:
    print(f"  ... and {len(employees_without_data) - 20} more employees")

# Check the specific user
print(f"\n=== CURRENTLY LOGGED IN USER (abin.k..sunny) ===")
for emp in employees_without_data:
    if emp['username'] == 'abin.k..sunny':
        print(f"  Employee ID: {emp['id']}")
        print(f"  Name: {emp['name']}")
        print(f"  Punch records: 0 (NO DATA)")
        print(f"\n  This is why the Track Attendance tab shows 'No punch records found'")
        break

c.close()
pc.close()
