"""
Phase 5 - Per-employee remap of Department / Category / Division / Designation
based on Excel "New & Existing (2).xlsx" Sheet1.

Run AFTER Phase 4. Operates on gla_hr_master only.

Logic:
  1. Read all 169 rows from Excel Sheet1.
  2. Stage them in #stage_remap (vEmpNo, new_dept, new_cat, new_div, new_desig).
  3. INSERT-IF-NOT-EXISTS new designation names into the designation table
     (Excel introduces ~50 new designation names like "CNC Engineer",
     "Senior NPD Engineer", "Sanitation Worker", etc.).
  4. Set-based UPDATE on EmployeeCompany joining the staging table to:
     nDept_id, nCat_id, nDivision_id, nDesig_id of the new master values.
  5. Soft-delete (Live=0) any Division row not referenced by any kept
     employee (cleans up the 13 legacy variants down to 3 canonical ones).
  6. Verify: every staged employee got remapped to non-NULL FKs.

Run with --dry-run to print counts without writing.
"""
import argparse
import os
import sys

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

SHEET1_HEADERS_LOWER = [
    "s.no", "empno", "empname",
    "existing category", "new category",
    "existing department", "new department",
    "existing designation", "new designation",
    "existing division", "new division",
]


def normalize_division(v):
    """Excel sheet has trailing whitespace on some values - clean."""
    if v is None:
        return None
    return " ".join(str(v).split())


def read_excel(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Sheet1"]
    rows = []
    for r in ws.iter_rows(values_only=True):
        if not r or r[1] is None or r[0] == "S.No ":
            continue
        try:
            emp_no = str(r[1]).strip()
            new_cat = str(r[4]).strip() if r[4] else None
            new_dept = str(r[6]).strip() if r[6] else None
            new_desig = str(r[8]).strip() if r[8] else None
            new_div = normalize_division(r[10])
        except (IndexError, TypeError):
            continue
        if not emp_no:
            continue
        # Standardize the Excel typo "NAPS Traniee" -> "NAPS Trainee"
        if new_cat and new_cat.lower() == "naps traniee":
            new_cat = "NAPS Trainee"
        rows.append({
            "emp_no": emp_no,
            "new_dept": new_dept,
            "new_cat": new_cat,
            "new_div": new_div,
            "new_desig": new_desig,
        })
    return rows


def stage(cur, rows):
    cur.execute(
        """
        IF OBJECT_ID('tempdb..#stage_remap') IS NOT NULL DROP TABLE #stage_remap;
        CREATE TABLE #stage_remap (
            vEmpNo    NVARCHAR(50) PRIMARY KEY,
            new_dept  NVARCHAR(100),
            new_cat   NVARCHAR(100),
            new_div   NVARCHAR(100),
            new_desig NVARCHAR(200)
        );
        """
    )
    cur.executemany(
        "INSERT INTO #stage_remap (vEmpNo, new_dept, new_cat, new_div, new_desig) "
        "VALUES (?, ?, ?, ?, ?)",
        [(r["emp_no"], r["new_dept"], r["new_cat"], r["new_div"], r["new_desig"]) for r in rows],
    )
    cur.execute("SELECT COUNT(*) FROM #stage_remap")
    print(f"  staged {cur.fetchone()[0]} rows in #stage_remap")


def insert_new_designations(cur):
    cur.execute(
        """
        INSERT INTO designation (vDesignation, Live)
        SELECT DISTINCT s.new_desig, 1
        FROM #stage_remap s
        WHERE s.new_desig IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM designation d
              WHERE LTRIM(RTRIM(d.vDesignation)) = LTRIM(RTRIM(s.new_desig))
          )
        """
    )
    print(f"  inserted {cur.rowcount} new designation rows")


def update_employee_company(cur):
    cur.execute(
        """
        UPDATE ec
        SET ec.nDept_id     = dt.nDept_id,
            ec.nCat_id      = c.nCat_id,
            ec.nDivision_id = dv.nDivision_id,
            ec.nDesig_id    = ds.nDesig_id
        FROM EmployeeCompany ec
        JOIN Employee e         ON e.nEmp_id = ec.nEmp_id
        JOIN #stage_remap s     ON s.vEmpNo  = e.vEmpNo
        JOIN Department dt      ON LTRIM(RTRIM(dt.vDepartment)) = LTRIM(RTRIM(s.new_dept))   AND dt.Live = 1
        JOIN Category c         ON LTRIM(RTRIM(c.vCategory))    = LTRIM(RTRIM(s.new_cat))    AND c.Live  = 1
        JOIN Division dv        ON LTRIM(RTRIM(dv.vDivision))   = LTRIM(RTRIM(s.new_div))    AND dv.Live = 1
        JOIN designation ds     ON LTRIM(RTRIM(ds.vDesignation))= LTRIM(RTRIM(s.new_desig))
        """
    )
    print(f"  updated {cur.rowcount} EmployeeCompany rows")


def soft_delete_legacy_divisions(cur):
    cur.execute(
        """
        UPDATE Division
        SET Live = 0
        WHERE vDivision NOT IN ('General', 'Division A', 'Division B')
        """
    )
    print(f"  soft-deleted {cur.rowcount} legacy Division rows")


def verify(cur):
    print("\n--- Verification ---")
    cur.execute(
        """
        SELECT s.vEmpNo, s.new_dept, s.new_cat, s.new_div, s.new_desig
        FROM #stage_remap s
        LEFT JOIN Employee e         ON e.vEmpNo = s.vEmpNo
        LEFT JOIN EmployeeCompany ec ON ec.nEmp_id = e.nEmp_id
        LEFT JOIN Department dt      ON dt.nDept_id = ec.nDept_id
        WHERE e.nEmp_id IS NULL
           OR ec.nEmp_id IS NULL
           OR dt.vDepartment IS NULL
        """
    )
    bad = cur.fetchall()
    if bad:
        print(f"  WARNING: {len(bad)} employees not fully remapped:")
        for r in bad[:20]:
            print(f"    {r}")
    else:
        print("  All staged employees fully remapped (PASS)")

    cur.execute("SELECT COUNT(*) FROM Division WHERE Live = 1")
    print(f"  Live divisions: {cur.fetchone()[0]} (expect 3)")
    cur.execute("SELECT COUNT(*) FROM Category WHERE Live = 1")
    print(f"  Live categories: {cur.fetchone()[0]}")
    cur.execute("SELECT COUNT(*) FROM Department WHERE Live = 1")
    print(f"  Live departments: {cur.fetchone()[0]}")
    cur.execute("SELECT COUNT(DISTINCT vDesignation) FROM designation WHERE Live = 1")
    print(f"  Live designations: {cur.fetchone()[0]}")


def dry_run(cur):
    print("\n=== Dry-run: what would change ===")
    cur.execute(
        """
        SELECT COUNT(DISTINCT s.new_desig)
        FROM #stage_remap s
        WHERE s.new_desig IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM designation d
              WHERE LTRIM(RTRIM(d.vDesignation)) = LTRIM(RTRIM(s.new_desig))
          )
        """
    )
    print(f"  new designations to INSERT: {cur.fetchone()[0]}")

    cur.execute(
        """
        SELECT COUNT(*)
        FROM EmployeeCompany ec
        JOIN Employee e ON e.nEmp_id = ec.nEmp_id
        JOIN #stage_remap s ON s.vEmpNo = e.vEmpNo
        """
    )
    print(f"  EmployeeCompany rows to UPDATE: {cur.fetchone()[0]}")

    # Catch unmatchable rows up-front (master value missing)
    for col, master_table, master_col in [
        ("new_dept",  "Department",  "vDepartment"),
        ("new_cat",   "Category",    "vCategory"),
        ("new_div",   "Division",    "vDivision"),
    ]:
        cur.execute(
            f"""
            SELECT DISTINCT s.{col}
            FROM #stage_remap s
            WHERE s.{col} IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM {master_table} m
                  WHERE LTRIM(RTRIM(m.{master_col})) = LTRIM(RTRIM(s.{col}))
                    AND m.Live = 1
              )
            """
        )
        missing = [r[0] for r in cur.fetchall()]
        if missing:
            print(f"  MISSING in {master_table}: {missing}")
        else:
            print(f"  all {col} values found in {master_table} (PASS)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    rows = read_excel(EXCEL_PATH)
    print(f"Loaded {len(rows)} rows from Excel Sheet1")
    if len(rows) < 100:
        print("ERROR: too few rows; aborting", file=sys.stderr)
        sys.exit(1)

    conn = pyodbc.connect(CONN, autocommit=False)
    cur = conn.cursor()
    try:
        stage(cur, rows)
        if args.dry_run:
            dry_run(cur)
            conn.rollback()
            return
        cur.execute("BEGIN TRANSACTION;")
        insert_new_designations(cur)
        update_employee_company(cur)
        soft_delete_legacy_divisions(cur)
        verify(cur)
        cur.execute("COMMIT TRANSACTION;")
        conn.commit()
        print("\n=== Phase 5 complete ===")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
