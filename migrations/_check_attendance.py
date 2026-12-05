"""Check if attendance/leave_*/etc. inherited from eHR exist and conflict."""
import pyodbc

c = pyodbc.connect(
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)
cur = c.cursor()
NEED = [
    "attendance","attendance_regularisation","leave_applications","leave_balances",
    "leave_history","meal_tokens","ot_entries","payroll","audit_logs",
    "canteen_logs","employee_documents","Punch_Tym",
]
for t in NEED:
    cur.execute(
        "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
        "WHERE TABLE_TYPE='BASE TABLE' AND TABLE_NAME=?",
        (t,),
    )
    r = cur.fetchone()
    if r:
        cur.execute(f"SELECT COUNT(*) FROM [{t}]")
        n = cur.fetchone()[0]
        print(f"  {t:30} EXISTS  rows={n}  (inherited from eHR -- needs drop)")
    else:
        print(f"  {t:30} not found  (will SELECT INTO cleanly)")
