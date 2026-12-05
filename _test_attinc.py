import pyodbc
conn = pyodbc.connect('DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;')
cursor = conn.cursor()
month = 1
year = 2026
cursor.execute(f"""SELECT
    ROW_NUMBER() OVER (ORDER BY ev.nEmpNo) AS SNo,
    ev.nEmpNo AS EmpNo,
    ev.vName AS Name,
    ev.vCategory AS Category,
    ev.vDivision AS Location,
    ev.vDesignation AS Designation,
    ROUND(ISNULL(ai.nPDays, 0), 1) AS PresentDays,
    ROUND(ISNULL(ai.nSDays, 0), 1) AS ScheduledDays,
    ROUND(ISNULL(ai.nPMPDays, 0), 1) AS PrevPresentDays,
    ROUND(ISNULL(ai.nPMSDays, 0), 1) AS PrevScheduledDays,
    ROUND(ISNULL(ai.nIncAmt, 0), 0) AS IncentiveAmount
FROM AttInc ai
INNER JOIN Eview ev ON ai.nEmp_id = ev.nEmp_id
WHERE ai.nMonth_id = {month} AND ai.nyear = {year}
ORDER BY ev.nEmpNo""")
rows = cursor.fetchall()
print(f"Total records: {len(rows)}")
cols = [col[0] for col in cursor.description]
print(f"Columns: {cols}")
for r in rows[:5]:
    print(list(r))
incentive_count = sum(1 for r in rows if r[10] > 0)
print(f"Records with incentive > 0: {incentive_count}")
conn.close()
