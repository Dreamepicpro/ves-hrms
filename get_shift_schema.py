import pyodbc

# Connect to eHR database
conn_ehr = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=eHR;'
    'UID=sa;'
    'PWD=Ehr@123;'
    'Trusted_Connection=yes;'
    'TrustServerCertificate=yes;',
    autocommit=True
)

cursor = conn_ehr.cursor()

# Get shift table structure
cursor.execute("""
    SELECT COLUMN_NAME, DATA_TYPE 
    FROM INFORMATION_SCHEMA.COLUMNS 
    WHERE TABLE_NAME = 'Shift'
    ORDER BY ORDINAL_POSITION
""")
print("=== eHR Shift Table Columns ===")
for row in cursor.fetchall():
    print(f"  {row[0]:<20} ({row[1]})")

# Get shift data
cursor.execute("SELECT TOP 10 * FROM Shift")
columns = [desc[0] for desc in cursor.description]
print(f"\n=== Shift Data ===")
rows = cursor.fetchall()
for row in rows:
    data = dict(zip(columns, row))
    print(f"{data}")

conn_ehr.close()
