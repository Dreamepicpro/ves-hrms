import pyodbc
conn = pyodbc.connect('DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;')
cursor = conn.cursor()

# Get full sample data from AttInc with employee info for a recent month
print('=== AttInc with Employee Info (Jan 2026) ===')
cursor.execute("""
    SELECT TOP 15
        ev.nEmpNo AS EmpNo,
        ev.vName AS Name,
        ev.vCategory AS Category,
        ev.vDivision AS Location,
        ev.vDesignation AS Designation,
        ai.nPDays AS PresentDays,
        ai.nSDays AS ScheduledDays,
        ai.nPMPDays AS PrevMonthPresentDays,
        ai.nPMSDays AS PrevMonthScheduledDays,
        ai.nIncAmt AS IncentiveAmount,
        ai.dof AS DateFrom,
        ai.dot AS DateTo
    FROM AttInc ai
    INNER JOIN Eview ev ON ai.nEmp_id = ev.nEmp_id
    WHERE ai.nMonth_id = 1 AND ai.nyear = 2026
    ORDER BY ev.nEmpNo
""")
cols = [col[0] for col in cursor.description]
print(f'  Columns: {cols}')
for r in cursor.fetchall():
    vals = [str(v) for v in r]
    print(f'  {vals}')

print()

# Count per period
print('=== AttInc Records by Period ===')
cursor.execute("""
    SELECT ai.nyear, ai.nMonth_id, COUNT(*) as cnt,
        SUM(CASE WHEN ai.nIncAmt > 0 THEN 1 ELSE 0 END) as with_incentive,
        ROUND(SUM(ISNULL(ai.nIncAmt, 0)), 0) as total_amt
    FROM AttInc ai
    GROUP BY ai.nyear, ai.nMonth_id
    ORDER BY ai.nyear DESC, ai.nMonth_id DESC
""")
for r in cursor.fetchall():
    print(f'  Year={r[0]}, Month={r[1]}, Records={r[2]}, WithIncentive={r[3]}, TotalAmt={r[4]}')

print()

# Check related stored procedures for attendance incentive
print('=== Looking for Att Incentive SP ===')
cursor.execute("SELECT name FROM sys.procedures WHERE name LIKE '%AttInc%' OR name LIKE '%AttendInc%' OR name LIKE '%Att_Inc%'")
for r in cursor.fetchall():
    print(f'  {r[0]}')

# Also check if there's a view or function
cursor.execute("SELECT name, type_desc FROM sys.objects WHERE name LIKE '%AttInc%' ORDER BY type_desc")
for r in cursor.fetchall():
    print(f'  {r[0]} ({r[1]})')

print()

# Check what ndatelog_Id maps to (period log)
print('=== Period Log Reference ===')
cursor.execute("SELECT TOP 5 nprdLog_id, DOS, DOC, nMonth_id, nYear FROM periodlog ORDER BY nprdLog_id DESC")
for r in cursor.fetchall():
    print(f'  LogId={r[0]}, DOS={r[1]}, DOC={r[2]}, Month={r[3]}, Year={r[4]}')

# Check if ESalary has incentive amount column matching AttInc
print()
print('=== ESalary Incentive columns sample (Jan 2026) ===')
cursor.execute("SELECT TOP 5 es.nEmp_id, es.nIncentives, es.GIncPay, es.GIncSal, es.nESPLInc, es.nFSPLInc, es.PRDNInc FROM ESalary es WHERE es.nYear=2026 AND es.nMonth_id=1 AND es.RLive=1 AND es.nIncentives > 0")
for r in cursor.fetchall():
    print(f'  EmpId={r[0]}, nIncentives={r[1]}, GIncPay={r[2]}, GIncSal={r[3]}, nESPLInc={r[4]}, nFSPLInc={r[5]}, PRDNInc={r[6]}')

conn.close()
