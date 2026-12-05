import pyodbc

# Check canteen_logs schema in ves_hrms
conn1 = pyodbc.connect(
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=ves_hrms;Trusted_Connection=yes;"
)
cursor1 = conn1.cursor()

# List all tables
print("=== ves_hrms TABLES ===")
cursor1.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME")
for row in cursor1.fetchall():
    print(row[0])

# Check canteen_logs schema
print("\n=== canteen_logs COLUMNS ===")
cursor1.execute("SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='canteen_logs' ORDER BY ORDINAL_POSITION")
rows = cursor1.fetchall()
if rows:
    for row in rows:
        print(f"  {row[0]} ({row[1]}, {row[2]})")
else:
    print("  TABLE NOT FOUND")

# Check meal_tokens schema
print("\n=== meal_tokens COLUMNS ===")
cursor1.execute("SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='meal_tokens' ORDER BY ORDINAL_POSITION")
rows = cursor1.fetchall()
if rows:
    for row in rows:
        print(f"  {row[0]} ({row[1]}, {row[2]})")
else:
    print("  TABLE NOT FOUND")

conn1.close()

# Check eHR Shift table
conn2 = pyodbc.connect(
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;"
)
cursor2 = conn2.cursor()

print("\n=== eHR Shift COLUMNS ===")
cursor2.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='Shift' ORDER BY ORDINAL_POSITION")
for row in cursor2.fetchall():
    print(f"  {row[0]}")

print("\n=== eHR Shift DATA ===")
cursor2.execute("SELECT * FROM Shift ORDER BY nShift_id")
cols = [col[0] for col in cursor2.description]
print(f"  {cols}")
for row in cursor2.fetchall():
    print(f"  {list(row)}")

# Check employee categories
conn1b = pyodbc.connect(
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=ves_hrms;Trusted_Connection=yes;"
)
cursor1b = conn1b.cursor()
print("\n=== Employee Categories in users ===")
cursor1b.execute("SELECT employee_category, COUNT(*) as cnt FROM users GROUP BY employee_category")
for row in cursor1b.fetchall():
    print(f"  {row[0]}: {row[1]}")

print("\n=== Hostel / Migrant info ===")
cursor1b.execute("SELECT employee_category, hostel_flag, COUNT(*) FROM users WHERE employee_category IN ('M001','W001') GROUP BY employee_category, hostel_flag")
for row in cursor1b.fetchall():
    print(f"  cat={row[0]}, hostel={row[1]}: {row[2]}")

conn1b.close()
conn2.close()
