"""Seed one open-ended shift_allocations row per active employee from their
current Employee.nSid. Without this, the new date-range view would appear
empty for the 169 roster — every employee already has a shift, so we just
record it as a row with start_date = hire_date (or today if missing) and
end_date NULL.

Idempotent: skips any (employee_id) that already has rows in shift_allocations.
"""
from datetime import date

import pyodbc

CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)


def main():
    conn = pyodbc.connect(CONN); cur = conn.cursor()

    cur.execute(
        """
        SELECT u.employee_id, e.nSid AS shift_id, s.vShift AS shift_name,
               COALESCE(u.hire_date, CAST(GETDATE() AS DATE)) AS start_date
        FROM users u
        JOIN Employee e ON e.vEmpNo = u.employee_id
        JOIN Shift s    ON s.nShift_id = e.nSid
        WHERE u.role = 'Employee' AND u.is_active = 1
          AND NOT EXISTS (SELECT 1 FROM shift_allocations sa WHERE sa.employee_id = u.employee_id)
        ORDER BY u.employee_id
        """
    )
    rows = cur.fetchall()
    print(f"Employees needing seed rows: {len(rows)}")

    if not rows:
        print("Nothing to do (all have allocations).")
        conn.close()
        return

    inserted = 0
    for r in rows:
        emp_id = r[0]
        shift_id = int(r[1])
        shift_name = r[2]
        start_dt = r[3].strftime("%Y-%m-%d") if hasattr(r[3], "strftime") else str(r[3])

        cur.execute(
            """
            INSERT INTO shift_allocations
              (employee_id, shift_id, shift_name, start_date, end_date, notes, created_by)
            VALUES (?, ?, ?, ?, NULL, 'Seeded from Employee.nSid', 'migration_18b')
            """,
            emp_id, shift_id, shift_name, start_dt,
        )
        inserted += 1

    conn.commit()
    cur.execute("SELECT COUNT(*) FROM shift_allocations")
    total = cur.fetchone()[0]
    print(f"Inserted: {inserted}, total rows now: {total}")
    conn.close()


if __name__ == "__main__":
    main()
