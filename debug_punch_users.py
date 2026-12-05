from engine.Db_connection import get_db_connection, get_checkinout_db_connection, get_punch_table_name

# Check which employees have punch records
pc = get_checkinout_db_connection()
pcu = pc.cursor()
t = get_punch_table_name()

# Get list of UserIds that have punch records
pcu.execute(f"""
    SELECT UserId, COUNT(*) as cnt 
    FROM [{t}] 
    GROUP BY UserId 
    ORDER BY UserId
""")
rows = pcu.fetchall()
print(f"Total employees with punch records: {len(rows)}")
print("\nSample employee IDs with punch data:")
for r in rows[:20]:
    print(f"  UserId {r['UserId']}: {r['cnt']} records")

# Get total count
pcu.execute(f"SELECT COUNT(*) as total FROM [{t}]")
total = pcu.fetchone()['total']
print(f"\nTotal punch records in {t}: {total}")

# Check if there are any users in HR database that match
c = get_db_connection()
cu = c.cursor()
user_ids = [r['UserId'] for r in rows[:20]]
placeholders = ','.join(['?' for _ in user_ids])
cu.execute(f"SELECT employee_id, full_name, username FROM users WHERE employee_id IN ({placeholders})", user_ids)
hr_users = cu.fetchall()
print(f"\nMatching users in HR database: {len(hr_users)}")
for u in hr_users[:10]:
    print(f"  {u['employee_id']}: {u['full_name']} (login: {u['username']})")

c.close()
pc.close()
