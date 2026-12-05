import pyodbc

conn = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=ves_hrms;'
    'UID=sa;'
    'PWD=Ehr@123;',
    autocommit=True
)
cursor = conn.cursor()

# SQL statements to add missing columns
alter_statements = [
    # audit_logs - add user_id and action columns
    "ALTER TABLE audit_logs ADD user_id NVARCHAR(50) NULL",
    "ALTER TABLE audit_logs ADD action NVARCHAR(100) NULL",
    
    # master_departments - add dept_code and is_active
    "ALTER TABLE master_departments ADD dept_code NVARCHAR(20) NULL",
    "ALTER TABLE master_departments ADD is_active BIT DEFAULT 1",
    
    # master_designations - add designation_code, category, is_active
    "ALTER TABLE master_designations ADD designation_code NVARCHAR(20) NULL",
    "ALTER TABLE master_designations ADD category NVARCHAR(50) NULL",
    "ALTER TABLE master_designations ADD is_active BIT DEFAULT 1",
    
    # master_divisions - add division_code and is_active
    "ALTER TABLE master_divisions ADD division_code NVARCHAR(20) NULL",
    "ALTER TABLE master_divisions ADD is_active BIT DEFAULT 1",
]

print("Adding missing columns to SQL Server tables...")
print("=" * 60)

for stmt in alter_statements:
    try:
        cursor.execute(stmt)
        print(f"OK: {stmt[:55]}...")
    except Exception as e:
        if "Column names in each table must be unique" in str(e):
            print(f"SKIP (exists): {stmt[:45]}...")
        else:
            print(f"ERROR: {str(e)[:50]}")

# Update dept_code, designation_code, division_code with values from name where NULL
print("\n" + "=" * 60)
print("Updating code columns with default values...")

try:
    cursor.execute("UPDATE master_departments SET dept_code = CONCAT('D', id) WHERE dept_code IS NULL")
    print(f"OK: Updated {cursor.rowcount} department codes")
except Exception as e:
    print(f"ERROR updating department codes: {str(e)[:50]}")

try:
    cursor.execute("UPDATE master_designations SET designation_code = CONCAT('DES', id) WHERE designation_code IS NULL")
    print(f"OK: Updated {cursor.rowcount} designation codes")
except Exception as e:
    print(f"ERROR updating designation codes: {str(e)[:50]}")

try:
    cursor.execute("UPDATE master_divisions SET division_code = CONCAT('DIV', id) WHERE division_code IS NULL")
    print(f"OK: Updated {cursor.rowcount} division codes")
except Exception as e:
    print(f"ERROR updating division codes: {str(e)[:50]}")

conn.close()
print("\nSchema updates completed!")
