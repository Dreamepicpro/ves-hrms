import sys
sys.path.insert(0, r'D:\HRApplicaiton\GLA_HR_Applications')
from engine.Db_connection import get_ehr_db_connection

conn = get_ehr_db_connection()
if not conn:
    print("ERROR: No connection")
    sys.exit(1)

c = conn.cursor()

# Check divisions
c.execute("SELECT nDivision_id, vDivision FROM Division WHERE Live = 1 ORDER BY vDivision")
rows = c.fetchall()
print("=== ALL DIVISIONS ===")
for r in rows:
    print(f"  id={r['nDivision_id']}, name='{r['vDivision']}'")

# Check AttInc table schema
print("\n=== AttInc TABLE COLUMNS ===")
c.execute("SELECT TOP 1 * FROM AttInc")
cols = [col[0] for col in c._cursor.description]
print(cols)

# Check if there's an off-roll category or employee type
print("\n=== DISTINCT CATEGORIES ===")
c.execute("SELECT DISTINCT vCategory FROM Eview ORDER BY vCategory")
rows = c.fetchall()
for r in rows:
    print(f"  '{r['vCategory']}'")

# Check employees in NAPS divisions
print("\n=== EMPLOYEES IN NAPS DIVISIONS ===")
c.execute("SELECT vDivision, COUNT(*) as cnt FROM Eview WHERE vDivision LIKE '%NAPS%' GROUP BY vDivision")
rows = c.fetchall()
for r in rows:
    print(f"  Division='{r['vDivision']}', Count={r['cnt']}")

# Check off-roll employees
print("\n=== OFF ROLL CHECK ===")
c.execute("SELECT vCategory, COUNT(*) as cnt FROM Eview WHERE vCategory LIKE '%OFF%' GROUP BY vCategory")
rows = c.fetchall()
for r in rows:
    print(f"  Category='{r['vCategory']}', Count={r['cnt']}")

conn.close()
print("\nDONE")
