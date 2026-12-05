import pyodbc

ehr_conn = pyodbc.connect(
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;"
)
ec = ehr_conn.cursor()

# Get one or two reps per shift
ec.execute("""
    SELECT e.vEmpNo, e.vName, s.nShift_id, s.vShift, s.vFrm, s.vTo
    FROM Eview e
    LEFT JOIN Shift s ON e.nSid = s.nShift_id
    WHERE s.nShift_id IN (2, 3, 4, 5, 6, 7, 11, 12, 13)
    ORDER BY s.nShift_id, e.vEmpNo
""")
rows = ec.fetchall()

current_shift = None
for r in rows:
    if r[2] != current_shift:
        current_shift = r[2]
        print(f"\n--- Shift ID {r[2]}: {r[3]} ({r[4]} - {r[5]}) ---")
        # Print header
        print(f"  {'Emp ID':<12} {'Name'}")
        # Print 3 employees per shift max
        count = 0
    if count < 3:
        print(f"  {str(r[0]):<12} {str(r[1])}")
        count += 1

ehr_conn.close()
