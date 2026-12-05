import sys
sys.path.insert(0, r'D:\HRApplicaiton\GLA_HR_Applications')
from engine.Db_connection import get_ehr_db_connection

conn = get_ehr_db_connection()
c = conn.cursor()

# Check employees in OFF ROLL divisions
print("=== EMPLOYEES IN OFF ROLL DIVISIONS ===")
c.execute("SELECT vDivision, vCategory, COUNT(*) as cnt FROM Eview WHERE vDivision LIKE '%OFF ROLL%' GROUP BY vDivision, vCategory ORDER BY vDivision, vCategory")
rows = c.fetchall()
for r in rows:
    print(f"  Division='{r['vDivision']}', Category='{r['vCategory']}', Count={r['cnt']}")

# Check if there's salary data for off-roll employees
print("\n=== OFF ROLL SALARY DATA (sample month) ===")
c.execute("""
    SELECT ev.vDivision, COUNT(*) as cnt 
    FROM ESalary es
    INNER JOIN Eview ev ON es.nEmp_id = ev.nEmp_id
    WHERE ev.vDivision LIKE '%OFF ROLL%' AND es.RLive = 1
    GROUP BY ev.vDivision
""")
rows = c.fetchall()
for r in rows:
    print(f"  Division='{r['vDivision']}', SalaryRecords={r['cnt']}")

# Check what WORKER category with OFF ROLL divisions looks like
print("\n=== OFF ROLL WORKER COUNT ===")
c.execute("""
    SELECT vDivision, COUNT(*) as cnt 
    FROM Eview 
    WHERE vDivision IN ('OFF ROLL', 'OFF ROLL A', 'OFF ROLL B', 'OFF ROLL GENERAL')
    AND vCategory = 'WORKER'
    GROUP BY vDivision
""")
rows = c.fetchall()
for r in rows:
    print(f"  Division='{r['vDivision']}', Workers={r['cnt']}")

# Check total off-roll employees
print("\n=== TOTAL OFF ROLL EMPLOYEES ===")
c.execute("SELECT COUNT(*) as cnt FROM Eview WHERE vDivision IN ('OFF ROLL', 'OFF ROLL A', 'OFF ROLL B', 'OFF ROLL GENERAL')")
r = c.fetchone()
print(f"  Total: {r['cnt']}")

conn.close()
print("DONE")
