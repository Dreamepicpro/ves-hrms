"""Find any object in gla_hr_master that case-insensitively matches the
ves_hrms tables we still need to create."""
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
        "SELECT name, type_desc FROM sys.objects WHERE LOWER(name) = LOWER(?)",
        (t,),
    )
    rows = cur.fetchall()
    if rows:
        for r in rows:
            print(f"  CONFLICT for {t!r}: {r[0]!r} type={r[1]}")
    else:
        print(f"  ok: {t}")
