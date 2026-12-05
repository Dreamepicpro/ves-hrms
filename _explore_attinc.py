import pyodbc
conn = pyodbc.connect('DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;')
cursor = conn.cursor()

# AttInc table schema
print('=== AttInc Table Schema ===')
cursor.execute("SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, IS_NULLABLE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'AttInc' ORDER BY ORDINAL_POSITION")
for r in cursor.fetchall():
    print(f'  {r[0]:30s} {r[1]:15s} {str(r[2] or ""):10s} {r[3]}')

print()

# AttInc sample data
print('=== AttInc Sample Data (TOP 5) ===')
cursor.execute("SELECT TOP 5 * FROM AttInc")
cols = [col[0] for col in cursor.description]
print(f'  Columns: {cols}')
for r in cursor.fetchall():
    print(f'  {list(r)}')

print()

# AttInc row count
cursor.execute("SELECT COUNT(*) FROM AttInc")
print(f'AttInc total rows: {cursor.fetchone()[0]}')

print()

# Check if it has month/year
cursor.execute("SELECT DISTINCT nYear, nMonth_id FROM AttInc ORDER BY nYear DESC, nMonth_id DESC")
rows = cursor.fetchall()
print('=== AttInc Available Periods ===')
for r in rows[:15]:
    print(f'  Year={r[0]}, Month={r[1]}')

print()

# Attinc_0 schema
print('=== Attinc_0 Table Schema ===')
cursor.execute("SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'Attinc_0' ORDER BY ORDINAL_POSITION")
for r in cursor.fetchall():
    print(f'  {r[0]:30s} {r[1]}')

print()

# Attinc_3 schema
print('=== Attinc_3 Table Schema ===')
cursor.execute("SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'Attinc_3' ORDER BY ORDINAL_POSITION")
for r in cursor.fetchall():
    print(f'  {r[0]:30s} {r[1]}')

print()

# Get the Incentivereports stored procedure definition
print('=== Incentivereports SP Definition ===')
cursor.execute("EXEC sp_helptext 'Incentivereports'")
for r in cursor.fetchall():
    print(r[0], end='')

conn.close()
