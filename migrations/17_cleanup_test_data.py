"""Delete every row created by 16_write_suite.py for TEST999.

Removes (children -> parent order, idempotent):
  attendance_regularisation, attendance,
  leave_history, leave_applications, leave_balances,
  documents, custom_requests, meal_tokens, audit_logs,
  users  (the row with employee_id='TEST999')

Reports rows deleted from each table and asserts the dummy is gone.
"""
import pyodbc

CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)
DUMMY_EMP_ID = "TEST999"

# (table_name, employee_id_column) -- order: children first, parent last
TARGETS = [
    ("attendance_regularisation", "employee_id"),
    ("attendance",                "employee_id"),
    ("leave_history",             "employee_id"),
    ("leave_applications",        "employee_id"),
    ("leave_balances",            "employee_id"),
    ("meal_tokens",               "employee_id"),
    ("ot_entries",                "employee_id"),
    ("audit_logs",                "user_id"),
    ("users",                     "employee_id"),
]


def main():
    conn = pyodbc.connect(CONN); cur = conn.cursor()
    print(f"Cleanup target: employee_id={DUMMY_EMP_ID}")
    print("-" * 60)
    total = 0
    for table, col in TARGETS:
        try:
            cur.execute(f"SELECT COUNT(*) FROM {table} WHERE {col}=?", DUMMY_EMP_ID)
            before = cur.fetchone()[0]
            if before == 0:
                print(f"  {table:30}  (no rows)")
                continue
            cur.execute(f"DELETE FROM {table} WHERE {col}=?", DUMMY_EMP_ID)
            print(f"  {table:30}  deleted {before}")
            total += before
        except pyodbc.Error as e:
            msg = str(e).splitlines()[0][:100]
            print(f"  {table:30}  ERR {msg}")
    conn.commit()

    cur.execute("SELECT COUNT(*) FROM users WHERE employee_id=?", DUMMY_EMP_ID)
    remaining = cur.fetchone()[0]
    print("-" * 60)
    print(f"Total rows deleted: {total}")
    print(f"Remaining users.{DUMMY_EMP_ID} rows: {remaining}  ({'OK' if remaining == 0 else 'FAIL'})")

    cur.execute("SELECT COUNT(*) FROM users WHERE role='Employee' AND is_active=1")
    print(f"Active Employee users now: {cur.fetchone()[0]} (expected 169)")

    conn.close()


if __name__ == "__main__":
    main()
