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

# Populate master_divisions from divisions
try:
    cursor.execute("""
        INSERT INTO master_divisions (division_name, division_code, is_active)
        SELECT d.division_name, 'DIV' + CAST(d.division_id AS VARCHAR), 1
        FROM divisions d
        WHERE NOT EXISTS (SELECT 1 FROM master_divisions m WHERE m.division_name = d.division_name)
    """)
    print(f"master_divisions: inserted {cursor.rowcount} rows")
except Exception as e:
    print(f"Error master_divisions: {e}")

# Add default branch
try:
    cursor.execute("""
        INSERT INTO master_branches (branch_name, branch_code, address, is_active)
        SELECT 'Head Office', 'HO', 'Main Branch', 1
        WHERE NOT EXISTS (SELECT 1 FROM master_branches WHERE branch_code = 'HO')
    """)
    print(f"master_branches: inserted {cursor.rowcount} rows")
except Exception as e:
    print(f"Error master_branches: {e}")

# Check counts
cursor.execute("SELECT COUNT(*) FROM master_departments")
print(f"Total master_departments: {cursor.fetchone()[0]}")

cursor.execute("SELECT COUNT(*) FROM master_divisions")
print(f"Total master_divisions: {cursor.fetchone()[0]}")

cursor.execute("SELECT COUNT(*) FROM master_branches")
print(f"Total master_branches: {cursor.fetchone()[0]}")

conn.close()
print("Done!")
