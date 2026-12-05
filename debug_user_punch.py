from engine.Db_connection import get_db_connection, get_checkinout_db_connection, get_punch_table_name

# Check the logged-in user
c = get_db_connection()
cu = c.cursor()
cu.execute("SELECT employee_id, full_name FROM users WHERE username = 'abin.k..sunny'")
r = cu.fetchone()
if r:
    print(f"User abin.k..sunny: employee_id={r['employee_id']}, name={r['full_name']}")
    emp_id = r['employee_id']
else:
    print("User not found")
    emp_id = None

if emp_id:
    # Check punch records
    pc = get_checkinout_db_connection()
    pcu = pc.cursor()
    t = get_punch_table_name()
    pcu.execute(f"SELECT COUNT(*) as cnt FROM [{t}] WHERE UserId = ?", (str(emp_id),))
    pr = pcu.fetchone()
    print(f"Punch records for this employee: {pr['cnt']}")
    
    if pr['cnt'] > 0:
        # Show sample records
        pcu.execute(f"SELECT TOP 5 UserId, LogDate, Direction FROM [{t}] WHERE UserId = ? ORDER BY LogDate DESC", (str(emp_id),))
        records = pcu.fetchall()
        print("\nSample records:")
        for rec in records:
            print(f"  {rec['LogDate']} - {rec['Direction']}")
    else:
        print(f"\nNo punch records found for UserId = '{emp_id}'")
        # Try to find similar IDs
        pcu.execute(f"SELECT TOP 5 DISTINCT UserId FROM [{t}] WHERE UserId LIKE ?", (f"%{emp_id[-3:]}%",))
        similar = pcu.fetchall()
        if similar:
            print(f"Similar UserIds found: {[s['UserId'] for s in similar]}")
    
    pc.close()

c.close()
