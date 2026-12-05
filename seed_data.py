import pyodbc
from datetime import datetime

# Connect to ves_hrms
conn = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=ves_hrms;'
    'UID=sa;'
    'PWD=Ehr@123;',
    autocommit=True
)
cursor = conn.cursor()

print("=" * 60)
print("SEEDING MISSING MASTER DATA")
print("=" * 60)

# 1. Seed Blood Groups
print("\n1. Blood Groups:")
cursor.execute("SELECT COUNT(*) FROM blood_groups")
if cursor.fetchone()[0] == 0:
    blood_groups = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']
    for bg in blood_groups:
        cursor.execute("INSERT INTO blood_groups (blood_group_name) VALUES (?)", (bg,))
    print(f"   Added {len(blood_groups)} blood groups")
else:
    print("   Blood groups already exist")

# 2. Create leave balances for all employees
print("\n2. Leave Balances:")
cursor.execute("SELECT COUNT(*) FROM leave_balances")
existing = cursor.fetchone()[0]
current_year = datetime.now().year

cursor.execute("""
    INSERT INTO leave_balances (employee_id, leave_year, casual_leave, sick_leave, earned_leave)
    SELECT u.employee_id, ?, 12, 12, 15
    FROM users u
    WHERE NOT EXISTS (
        SELECT 1 FROM leave_balances lb 
        WHERE lb.employee_id = u.employee_id AND lb.leave_year = ?
    )
""", (current_year, current_year))
print(f"   Created leave balances for {cursor.rowcount} employees (year {current_year})")

# 3. Check for designations in eHR and migrate
print("\n3. Designations:")
try:
    ehr_conn = pyodbc.connect(
        'DRIVER={SQL Server};'
        'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
        'DATABASE=eHR;'
        'UID=sa;'
        'PWD=Ehr@123;'
    )
    ehr_cursor = ehr_conn.cursor()
    
    # Check if Designation table exists in eHR
    ehr_cursor.execute("SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'Designation'")
    if ehr_cursor.fetchone():
        # Get designations from eHR
        ehr_cursor.execute("SELECT * FROM Designation")
        columns = [col[0] for col in ehr_cursor.description]
        print(f"   Found Designation table with columns: {columns}")
        
        # Get sample data
        ehr_cursor.execute("SELECT TOP 5 * FROM Designation")
        for row in ehr_cursor.fetchall():
            print(f"   Sample: {row}")
    else:
        print("   Designation table not found in eHR")
        
        # List all tables in eHR
        ehr_cursor.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME")
        print("   Available tables in eHR:")
        for row in ehr_cursor.fetchall():
            print(f"      - {row[0]}")
    
    ehr_conn.close()
except Exception as e:
    print(f"   Error checking eHR: {e}")

# 4. Check etimetracklite1 database for punch data
print("\n4. Punch Data (etimetracklite1):")
try:
    punch_conn = pyodbc.connect(
        'DRIVER={SQL Server};'
        'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
        'DATABASE=etimetracklite1;'
        'UID=sa;'
        'PWD=Ehr@123;'
    )
    punch_cursor = punch_conn.cursor()
    
    # List tables with DeviceLogs pattern
    punch_cursor.execute("""
        SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES 
        WHERE TABLE_NAME LIKE 'DeviceLogs%' 
        ORDER BY TABLE_NAME DESC
    """)
    device_logs_tables = [r[0] for r in punch_cursor.fetchall()]
    print(f"   Found {len(device_logs_tables)} DeviceLogs tables:")
    for t in device_logs_tables[:5]:
        print(f"      - {t}")
    
    # Get columns from latest table
    if device_logs_tables:
        latest_table = device_logs_tables[0]
        punch_cursor.execute(f"""
            SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_NAME = '{latest_table}' ORDER BY ORDINAL_POSITION
        """)
        print(f"\n   Columns in {latest_table}:")
        for col, dtype in punch_cursor.fetchall():
            print(f"      {col}: {dtype}")
        
        # Get sample data
        punch_cursor.execute(f"SELECT TOP 3 * FROM [{latest_table}]")
        print(f"\n   Sample data from {latest_table}:")
        for row in punch_cursor.fetchall():
            print(f"      {row}")
    
    punch_conn.close()
except Exception as e:
    print(f"   Error: {e}")

# Final status
print("\n" + "=" * 60)
print("FINAL DATABASE STATUS")
print("=" * 60)

cursor.execute("SELECT COUNT(*) FROM blood_groups")
print(f"   blood_groups: {cursor.fetchone()[0]}")
cursor.execute("SELECT COUNT(*) FROM leave_balances")
print(f"   leave_balances: {cursor.fetchone()[0]}")
cursor.execute("SELECT COUNT(*) FROM master_designations")
print(f"   master_designations: {cursor.fetchone()[0]}")

conn.close()
print("\nDone!")
