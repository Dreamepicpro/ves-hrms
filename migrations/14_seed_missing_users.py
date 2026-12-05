"""Seed login records for the 28 employees who are in Eview(Live=1) but
have no row in `users`. Without these, HR Dashboard's employee list shows
only 140 active rows instead of the full 169.

Each new user gets:
  - username       = 'emp<empno>'
  - email          = '<empno>@ves.com'
  - password_hash  = bcrypt('Welcome@123')   (must_change_password=1)
  - role           = 'Employee', is_active=1, account_status='Active'
  - denormalized   department / position / division / employee_category /
                   shift / hire_date  pulled from Eview

Idempotent: skips any employee_id that already has a users row.
"""
from datetime import datetime

import bcrypt
import pyodbc

CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)

DEFAULT_PASSWORD = "Welcome@123"


def main():
    conn = pyodbc.connect(CONN)
    cur = conn.cursor()

    cur.execute(
        """
        SELECT ev.vEmpNo, ev.vName, ev.vDepartment, ev.vDesignation,
               ev.vDivision, ev.vCategory, ev.nSid, ev.DOJ
        FROM Eview ev
        LEFT JOIN users u ON u.employee_id = ev.vEmpNo
        WHERE ev.Live = 1 AND u.id IS NULL
        ORDER BY ev.vEmpNo
        """
    )
    missing = cur.fetchall()
    print(f"Missing users to seed: {len(missing)}")
    if not missing:
        print("Nothing to do.")
        conn.close()
        return

    pw_hash = bcrypt.hashpw(DEFAULT_PASSWORD.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    now = datetime.now().isoformat()

    inserted = skipped = 0
    for r in missing:
        emp_no = str(r[0]).strip()
        full_name = (r[1] or "").strip()
        dept = r[2]
        desig = r[3]
        division = r[4]
        category = r[5]
        shift_id = r[6]
        doj = r[7]

        username = f"emp{emp_no}"
        email = f"{emp_no}@ves.com"
        leave_balance = 12 if (category or "").lower() == "staff" else 6
        hire_date_str = doj.strftime("%Y-%m-%d") if doj else None
        shift_int = int(shift_id) if shift_id is not None else None

        cur.execute("SELECT 1 FROM users WHERE username=? OR employee_id=?", username, emp_no)
        if cur.fetchone():
            skipped += 1
            continue

        cur.execute(
            """
            INSERT INTO users (
                employee_id, username, full_name, email, password_hash, role,
                department, position, division, employee_category, shift, hire_date,
                leave_balance, is_active, account_status, must_change_password,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'Employee',
                      ?, ?, ?, ?, ?, ?,
                      ?, 1, 'Active', 1,
                      ?, ?)
            """,
            emp_no, username, full_name, email, pw_hash,
            dept, desig, division, category, shift_int, hire_date_str,
            leave_balance, now, now,
        )
        inserted += 1
        print(f"  + {emp_no:6}  {username:20}  {full_name}")

    conn.commit()
    cur.execute("SELECT COUNT(*) FROM users WHERE role='Employee' AND is_active=1")
    active_now = cur.fetchone()[0]
    cur.execute(
        "SELECT COUNT(*) FROM Eview ev "
        "JOIN users u ON u.employee_id=ev.vEmpNo AND u.role='Employee' AND u.is_active=1 "
        "WHERE ev.Live=1"
    )
    matched = cur.fetchone()[0]

    print()
    print(f"Inserted: {inserted}, skipped: {skipped}")
    print(f"Active Employee users now: {active_now}")
    print(f"Active users matched to Eview(Live=1): {matched} / 169")
    print(f"Default password for the new accounts: {DEFAULT_PASSWORD!r} (must_change_password=1)")
    conn.close()


if __name__ == "__main__":
    main()
