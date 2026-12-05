"""
Phase 3 — Delete every employee NOT in the Excel keep-list.

Run AFTER Phase 2. Operates on gla_hr_master only. Originals untouched.

Logic:
  1. Read 169 EmpNos from "New & Existing (2).xlsx" Sheet1.
  2. Build temp table #KeepEmpNos in gla_hr_master.
  3. Hard-delete every employee row (across all eHR + ves_hrms tables) whose
     EmpNo is NOT in the keep-list — EXCEPT users with role IN ('Admin','HR','MD'),
     which we always keep so the system stays usable.
  4. Wrap everything in one transaction with SET XACT_ABORT ON. Rolls back if
     any step fails.

Verify mode: pass --dry-run to print row counts without deleting.
"""
import os
import sys
import argparse

import openpyxl
import pyodbc

HERE = os.path.dirname(os.path.abspath(__file__))
EXCEL_PATH = os.path.join(HERE, "..", "New & Existing (2).xlsx")

CONN = (
    "DRIVER={SQL Server};"
    "SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;"
    "UID=sa;PWD=Ehr@123;"
)

# ves_hrms-side employee child tables (now in gla_hr_master), keyed by employee_id (NVARCHAR)
VES_CHILD_TABLES = [
    "meal_tokens",
    "ot_entries",
    "attendance_regularisation",
    "attendance",
    "leave_history",
    "leave_applications",
    "leave_balances",
    "payroll",
    "employee_documents",
]

# eHR-side employee child tables, keyed by nEmp_id (INT) which links to Employee.nEmp_id
# We'll resolve nEmp_id via Employee join on vEmpNo (string match against keep list).
EHR_CHILD_TABLES = [
    "EProofNos",
    "EContact",
    "EAddress",
    "ESalary",
    "EStudies",
    "ERelation",
    "EExperience",
    "EmpLanguages",
    "EmpAmenities",
    "EmployeeCompany",
]


def read_keep_list(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Sheet1"]
    emps = []
    for row in ws.iter_rows(values_only=True):
        if not row or row[1] is None or row[0] == "S.No ":
            continue
        emp_no = str(row[1]).strip()
        if emp_no:
            emps.append(emp_no)
    return emps


def stage_keep_list(cur, emps):
    cur.execute(
        """
        IF OBJECT_ID('tempdb..#KeepEmpNos') IS NOT NULL DROP TABLE #KeepEmpNos;
        CREATE TABLE #KeepEmpNos (vEmpNo NVARCHAR(50) PRIMARY KEY);
        """
    )
    cur.executemany("INSERT INTO #KeepEmpNos (vEmpNo) VALUES (?)", [(e,) for e in emps])
    cur.execute("SELECT COUNT(*) FROM #KeepEmpNos")
    n = cur.fetchone()[0]
    print(f"  Staged {n} EmpNos in #KeepEmpNos")
    return n


def dry_run(cur):
    print("\n=== Dry-run: rows that would be deleted ===\n")

    # ves_hrms-side: keyed by employee_id (NVARCHAR), preserve Admin/HR/MD
    print("--- ves_hrms-side (would-delete counts) ---")
    cur.execute(
        """
        SELECT COUNT(*) FROM users u
        WHERE u.employee_id NOT IN (SELECT vEmpNo FROM #KeepEmpNos)
          AND u.role NOT IN ('Admin','HR','MD')
        """
    )
    print(f"  users (Employee-role only):            {cur.fetchone()[0]} rows")

    for t in VES_CHILD_TABLES:
        cur.execute(
            f"""
            SELECT COUNT(*) FROM {t} c
            WHERE c.employee_id NOT IN (SELECT vEmpNo FROM #KeepEmpNos)
              AND c.employee_id NOT IN (SELECT employee_id FROM users WHERE role IN ('Admin','HR','MD'))
            """
        )
        print(f"  {t:35} {cur.fetchone()[0]} rows")

    # eHR-side: keyed by nEmp_id, resolved via Employee.vEmpNo
    print("\n--- eHR-side (would-delete counts) ---")
    cur.execute(
        """
        SELECT COUNT(*) FROM Employee e
        WHERE e.vEmpNo NOT IN (SELECT vEmpNo FROM #KeepEmpNos)
        """
    )
    print(f"  Employee:                              {cur.fetchone()[0]} rows")

    for t in EHR_CHILD_TABLES:
        cur.execute(
            f"""
            SELECT COUNT(*) FROM {t} c
            WHERE c.nEmp_id IN (
                SELECT e.nEmp_id FROM Employee e
                WHERE e.vEmpNo NOT IN (SELECT vEmpNo FROM #KeepEmpNos)
            )
            """
        )
        print(f"  {t:35} {cur.fetchone()[0]} rows")

    print("\n=== Dry-run complete; no rows deleted ===")


def execute_deletes(cur):
    print("\n=== Executing deletes (transactional) ===\n")
    cur.execute("SET XACT_ABORT ON; BEGIN TRANSACTION;")

    # ves_hrms-side first (employee_id-keyed)
    for t in VES_CHILD_TABLES:
        cur.execute(
            f"""
            DELETE FROM {t}
            WHERE employee_id NOT IN (SELECT vEmpNo FROM #KeepEmpNos)
              AND employee_id NOT IN (SELECT employee_id FROM users WHERE role IN ('Admin','HR','MD'))
            """
        )
        print(f"  deleted from {t:35} rowcount={cur.rowcount}")

    cur.execute(
        """
        DELETE FROM users
        WHERE employee_id NOT IN (SELECT vEmpNo FROM #KeepEmpNos)
          AND role NOT IN ('Admin','HR','MD')
        """
    )
    print(f"  deleted from {'users':35} rowcount={cur.rowcount}")

    # eHR-side: snapshot the doomed nEmp_id list, then delete children, then parent.
    cur.execute(
        """
        IF OBJECT_ID('tempdb..#DoomedEmpIds') IS NOT NULL DROP TABLE #DoomedEmpIds;
        SELECT e.nEmp_id INTO #DoomedEmpIds
        FROM Employee e
        WHERE e.vEmpNo NOT IN (SELECT vEmpNo FROM #KeepEmpNos);
        """
    )
    cur.execute("SELECT COUNT(*) FROM #DoomedEmpIds")
    print(f"  doomed eHR nEmp_ids: {cur.fetchone()[0]}")

    for t in EHR_CHILD_TABLES:
        cur.execute(
            f"DELETE FROM {t} WHERE nEmp_id IN (SELECT nEmp_id FROM #DoomedEmpIds)"
        )
        print(f"  deleted from {t:35} rowcount={cur.rowcount}")

    cur.execute(
        "DELETE FROM Employee WHERE nEmp_id IN (SELECT nEmp_id FROM #DoomedEmpIds)"
    )
    print(f"  deleted from {'Employee':35} rowcount={cur.rowcount}")

    cur.execute("COMMIT TRANSACTION;")
    print("\n=== Commit successful ===")


def post_assert(cur):
    print("\n--- Post-delete row counts ---")
    cur.execute("SELECT COUNT(*) FROM Employee")
    print(f"  Employee:           {cur.fetchone()[0]} (expect 169)")
    cur.execute("SELECT COUNT(*) FROM users WHERE role='Employee'")
    print(f"  users (Employee):   {cur.fetchone()[0]} (expect <= 169)")
    cur.execute("SELECT COUNT(*) FROM users WHERE role IN ('Admin','HR','MD')")
    print(f"  users (Admin/HR/MD):{cur.fetchone()[0]} (expect 8)")
    cur.execute("SELECT COUNT(*) FROM Eview")
    print(f"  Eview (live):       {cur.fetchone()[0]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Print counts without deleting")
    args = ap.parse_args()

    if not os.path.exists(EXCEL_PATH):
        print(f"ERROR: Excel not found at {EXCEL_PATH}", file=sys.stderr)
        sys.exit(1)

    emps = read_keep_list(EXCEL_PATH)
    print(f"Loaded {len(emps)} EmpNos from Excel (expected 169)")
    if len(emps) < 100:
        print("ERROR: keep-list looks too small, aborting.", file=sys.stderr)
        sys.exit(1)

    conn = pyodbc.connect(CONN, autocommit=False)
    cur = conn.cursor()
    try:
        stage_keep_list(cur, emps)
        if args.dry_run:
            dry_run(cur)
        else:
            execute_deletes(cur)
            post_assert(cur)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
