import pyodbc

conn = pyodbc.connect('DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;')
cursor = conn.cursor()

# Get list of key tables
print("=== KEY TABLES IN eHR DATABASE ===")
tables_to_check = ['Eview', 'Employee', 'EVariables', 'ESalary', 'EmpSalVar', 'EAttendance']

for table in tables_to_check:
    try:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        print(f"\n{table}: {count} records")
        
        # Get columns
        cursor.execute(f"SELECT TOP 0 * FROM {table}")
        cols = [c[0] for c in cursor.description]
        print(f"  Columns ({len(cols)}): {', '.join(cols[:10])}{'...' if len(cols) > 10 else ''}")
    except Exception as e:
        print(f"\n{table}: Error - {e}")

# Check Employee table structure specifically
print("\n\n=== EMPLOYEE TABLE STRUCTURE ===")
cursor.execute("SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'Employee' ORDER BY ORDINAL_POSITION")
for row in cursor.fetchall():
    print(f"  {row[0]}: {row[1]} (nullable: {row[2]})")

conn.close()
