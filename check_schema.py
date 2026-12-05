import pyodbc

conn = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=ves_hrms;'
    'UID=sa;'
    'PWD=Ehr@123;'
)
cursor = conn.cursor()

def show_table_columns(table_name):
    print(f"\n{'='*60}")
    print(f"TABLE: {table_name}")
    print(f"{'='*60}")
    cursor.execute(f"""
        SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE 
        FROM INFORMATION_SCHEMA.COLUMNS 
        WHERE TABLE_NAME = '{table_name}' 
        ORDER BY ORDINAL_POSITION
    """)
    rows = cursor.fetchall()
    if rows:
        for r in rows:
            print(f"  {r[0]:30} {r[1]:15} {r[2]}")
    else:
        print("  TABLE DOES NOT EXIST!")

# Check all relevant tables
tables = [
    'audit_logs',
    'master_departments', 
    'master_designations',
    'master_divisions',
    'departments',
    'divisions',
    'designations'
]

for table in tables:
    show_table_columns(table)

conn.close()
