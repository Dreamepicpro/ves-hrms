"""Check which target tables already exist in gla_hr_master before Phase 2."""
import pyodbc

c = pyodbc.connect(
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)
cur = c.cursor()
TARGETS = [
    "attendance","attendance_regularisation","users","blood_groups",
    "departments","designations","divisions","holidays",
    "master_branches","master_departments","master_designations","master_divisions",
    "meal_tokens","ot_entries","payroll","leave_applications","leave_balances",
    "leave_history","audit_logs","canteen_logs","employee_documents","Punch_Tym",
]
placeholders = ",".join("?" for _ in TARGETS)
cur.execute(
    f"""
    SELECT TABLE_NAME
    FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_TYPE='BASE TABLE' AND TABLE_NAME IN ({placeholders})
    ORDER BY TABLE_NAME
    """,
    TARGETS,
)
existing = [r[0] for r in cur.fetchall()]
print(f"Tables that already exist in gla_hr_master ({len(existing)}):")
for t in existing:
    cur.execute(f"SELECT COUNT(*) FROM [{t}]")
    print(f"  {t:30} rows={cur.fetchone()[0]}")
print(f"\nTotal target tables: {len(TARGETS)}")
print(f"Will need DROP-and-recopy: {len(existing)}")
print(f"Will be plain SELECT INTO: {len(TARGETS) - len(existing)}")
