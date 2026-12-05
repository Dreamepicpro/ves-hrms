import pyodbc
conn = pyodbc.connect('DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;')
cursor = conn.cursor()

# Find stored procedures related to incentive or att incentive
cursor.execute("SELECT name FROM sys.procedures WHERE name LIKE '%Incentive%' OR name LIKE '%AttInc%' OR name LIKE '%AttendInc%' ORDER BY name")
rows = cursor.fetchall()
print('=== Stored Procedures (Incentive) ===')
for r in rows:
    print(f'  {r[0]}')

print()

# Find tables related to incentive
cursor.execute("SELECT name FROM sys.tables WHERE name LIKE '%Incentive%' OR name LIKE '%AttInc%' OR name LIKE '%incentive%' ORDER BY name")
rows = cursor.fetchall()
print('=== Tables (Incentive) ===')
for r in rows:
    print(f'  {r[0]}')

print()

# Check ESalary columns that might hold incentive data
cursor.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'ESalary' AND (COLUMN_NAME LIKE '%Inc%' OR COLUMN_NAME LIKE '%incentive%' OR COLUMN_NAME LIKE '%Att%') ORDER BY COLUMN_NAME")
rows = cursor.fetchall()
print('=== ESalary columns with Inc/Att ===')
for r in rows:
    print(f'  {r[0]}')

print()

# Also check for attendance-related columns in ESalary
cursor.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'ESalary' AND COLUMN_NAME LIKE '%nAtt%' ORDER BY COLUMN_NAME")
rows = cursor.fetchall()
print('=== ESalary nAtt columns ===')
for r in rows:
    print(f'  {r[0]}')

print()

# Check all stored procedures with Att in name
cursor.execute("SELECT name FROM sys.procedures WHERE name LIKE '%Att%' ORDER BY name")
rows = cursor.fetchall()
print('=== Stored Procedures (Att) ===')
for r in rows:
    print(f'  {r[0]}')

conn.close()
