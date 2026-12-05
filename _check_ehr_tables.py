"""Quick script to check eHR database tables and columns"""
from engine.Db_connection import get_ehr_db_connection

conn = get_ehr_db_connection()
if not conn:
    print("ERROR: Cannot connect to eHR database")
    exit(1)

cursor = conn.cursor()

# List all tables
cursor.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME")
rows = cursor.fetchall()
print("=== Tables in eHR ===")
for r in rows:
    print(f"  {r['TABLE_NAME']}")

# Check specific tables used in salary reports
for table in ['ESalary', 'Eview', 'EMonthDays', 'ESalarySplitup', 'EVariables']:
    print(f"\n=== Columns in {table} ===")
    try:
        cursor.execute(f"SELECT TOP 0 * FROM {table}")
        cols = [col[0] for col in cursor._cursor.description]
        for c in cols:
            print(f"  {c}")
    except Exception as e:
        print(f"  ERROR: {e}")

# Check if ESalary has data
print("\n=== ESalary sample data ===")
try:
    cursor.execute("SELECT TOP 3 * FROM ESalary")
    rows = cursor.fetchall()
    if rows:
        cols = list(rows[0].keys())
        print(f"  Columns: {cols}")
        for r in rows:
            print(f"  Row: nYear={r.get('nYear')}, nMonth_id={r.get('nMonth_id')}, RLive={r.get('RLive')}")
    else:
        print("  No data found")
except Exception as e:
    print(f"  ERROR: {e}")

# Check available periods
print("\n=== Available periods ===")
try:
    cursor.execute("SELECT DISTINCT nYear, nMonth_id FROM ESalary WHERE RLive = 1 ORDER BY nYear DESC, nMonth_id DESC")
    rows = cursor.fetchall()
    for r in rows:
        print(f"  Year={r['nYear']}, Month={r['nMonth_id']}")
except Exception as e:
    print(f"  ERROR: {e}")

conn.close()
print("\nDone!")
