import sys
sys.path.insert(0, r'D:\HRApplicaiton\GLA_HR_Applications')
from engine.Db_connection import get_ehr_db_connection

conn = get_ehr_db_connection()
if not conn:
    print("ERROR: No connection")
    sys.exit(1)

c = conn.cursor()
c.execute("SELECT nDept_id as id, vDepartment as department_name FROM Department WHERE Live = 1 ORDER BY vDepartment")
rows = c.fetchall()
print(f"DEPT_COUNT={len(rows)}")
if rows:
    for r in rows[:3]:
        print(f"ROW: {dict(r)}")
        print(f"KEYS: {list(r.keys())}")
conn.close()
print("DONE")
