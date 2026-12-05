"""Check eHR lookup tables structure"""
from engine.Db_connection import get_ehr_db_connection

conn = get_ehr_db_connection()
cursor = conn.cursor()

print("=== SEARCHING FOR LOOKUP TABLES ===\n")

# Search for tables
patterns = ['%ection%', '%rade%', '%obRole%', 'Level', '%elation%']
for pattern in patterns:
    print(f"Pattern: {pattern}")
    cursor.execute(f"SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME LIKE '{pattern}' ORDER BY TABLE_NAME")
    tables = cursor.fetchall()
    for t in tables:
        print(f"  - {dict(t)['TABLE_NAME']}")
    print()

# Check specific tables that might exist
tables_to_check = ['Section', 'Sections', 'Grade', 'Grades', 'JobRole', 'JobRoles', 'Level', 'Levels', 'RelationType', 'RelationTypes']

print("\n=== CHECKING SPECIFIC TABLES ===\n")
for table in tables_to_check:
    try:
        cursor.execute(f"SELECT TOP 3 * FROM {table}")
        if cursor.description:
            cols = [col[0] for col in cursor._cursor.description]
            print(f"{table} TABLE:")
            print(f"  Columns: {cols}")
            rows = cursor.fetchall()
            for r in rows:
                print(f"  Row: {dict(r)}")
            print()
    except Exception as e:
        print(f"{table}: Not found or error - {str(e)[:80]}")

conn.close()
print("\nDone!")
