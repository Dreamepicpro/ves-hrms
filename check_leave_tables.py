"""Check ves_hrms database schema for leave-related tables"""
import pyodbc

SQLSERVER_CONN_STR = (
    "DRIVER={SQL Server};"
    "SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=ves_hrms;"
    "UID=sa;"
    "PWD=Ehr@123;"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)

conn = pyodbc.connect(SQLSERVER_CONN_STR)
cursor = conn.cursor()

# 1. All tables in ves_hrms
print("=" * 70)
print("1. ALL TABLES IN ves_hrms DATABASE")
print("=" * 70)
cursor.execute("""
    SELECT TABLE_NAME 
    FROM INFORMATION_SCHEMA.TABLES 
    WHERE TABLE_TYPE = 'BASE TABLE'
    ORDER BY TABLE_NAME
""")
for row in cursor.fetchall():
    print(f"  {row[0]}")

# 2. Schema of leave_applications
print("\n" + "=" * 70)
print("2. SCHEMA OF leave_applications TABLE")
print("=" * 70)
cursor.execute("""
    SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, IS_NULLABLE, COLUMN_DEFAULT
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'leave_applications'
    ORDER BY ORDINAL_POSITION
""")
rows = cursor.fetchall()
if rows:
    print(f"  {'COLUMN_NAME':<30} {'DATA_TYPE':<15} {'MAX_LEN':<10} {'NULLABLE':<10} {'DEFAULT'}")
    print(f"  {'-'*30} {'-'*15} {'-'*10} {'-'*10} {'-'*20}")
    for r in rows:
        print(f"  {str(r[0]):<30} {str(r[1]):<15} {str(r[2]):<10} {str(r[3]):<10} {str(r[4])}")
else:
    print("  *** TABLE NOT FOUND ***")

# 3. Schema of leave_balances
print("\n" + "=" * 70)
print("3. SCHEMA OF leave_balances TABLE")
print("=" * 70)
cursor.execute("""
    SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, IS_NULLABLE, COLUMN_DEFAULT
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'leave_balances'
    ORDER BY ORDINAL_POSITION
""")
rows = cursor.fetchall()
if rows:
    print(f"  {'COLUMN_NAME':<30} {'DATA_TYPE':<15} {'MAX_LEN':<10} {'NULLABLE':<10} {'DEFAULT'}")
    print(f"  {'-'*30} {'-'*15} {'-'*10} {'-'*10} {'-'*20}")
    for r in rows:
        print(f"  {str(r[0]):<30} {str(r[1]):<15} {str(r[2]):<10} {str(r[3]):<10} {str(r[4])}")
else:
    print("  *** TABLE NOT FOUND ***")

# 4. Row counts
print("\n" + "=" * 70)
print("4. ROW COUNTS")
print("=" * 70)
for table in ['leave_applications', 'leave_balances']:
    try:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        print(f"  {table}: {count} rows")
    except Exception as e:
        print(f"  {table}: ERROR - {e}")

# 5. Sample data from leave_balances
print("\n" + "=" * 70)
print("5. SAMPLE DATA FROM leave_balances (TOP 5)")
print("=" * 70)
try:
    cursor.execute("SELECT TOP 5 * FROM leave_balances")
    cols = [col[0] for col in cursor.description]
    rows = cursor.fetchall()
    if rows:
        print(f"  Columns: {cols}")
        for i, r in enumerate(rows):
            print(f"\n  Row {i+1}:")
            for j, col in enumerate(cols):
                print(f"    {col}: {r[j]}")
    else:
        print("  No data found")
except Exception as e:
    print(f"  ERROR: {e}")

conn.close()
print("\nDone.")
