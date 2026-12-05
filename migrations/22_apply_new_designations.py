"""Req 1 — apply the FINAL new designations from
'New excel/Software data 29-05-2026.xlsx' (sheet 'Designation') and retire
old/unused designations so dropdowns show only the new names.

Steps:
  1. Read sheet: EmpNo -> New Designation (trimmed).
  2. Ensure each new designation exists in dbo.designation (Live=1); insert if missing.
  3. Update EmployeeCompany.nDesig_id for each employee (matched by Employee.vEmpNo).
  4. Soft-delete (Live=0) any designation not referenced by a Live employee.
  5. Report: unmatched EmpNos, before/after Live counts, distinct used.

Idempotent: re-running converges to the same state.
"""
import openpyxl
import pyodbc

XLSX = r"D:\HRApplicaiton\GLA_HR_Applications\New excel\Software data 29-05-2026.xlsx"
CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)


def read_sheet():
    wb = openpyxl.load_workbook(XLSX, data_only=True, read_only=True)
    ws = wb["Designation"]
    rows = []
    header_seen = False
    for r in ws.iter_rows(values_only=True):
        if not header_seen:
            header_seen = True
            continue
        if r is None or r[1] is None:
            continue
        empno = str(r[1]).strip()
        new_desig = (str(r[4]).strip() if r[4] is not None else "")
        if empno and new_desig:
            rows.append((empno, new_desig))
    return rows


def main():
    pairs = read_sheet()
    print(f"Rows read from sheet: {len(pairs)}")

    conn = pyodbc.connect(CONN)
    cur = conn.cursor()

    # Before snapshot
    cur.execute("SELECT COUNT(*) FROM designation WHERE Live=1")
    before_live = cur.fetchone()[0]
    print(f"designation Live=1 before: {before_live}")

    # 2. Ensure each distinct new designation exists (Live=1); build name->id map
    distinct_desigs = sorted({d for _, d in pairs})
    name_to_id = {}
    inserted_desigs = 0
    for d in distinct_desigs:
        cur.execute(
            "SELECT TOP 1 nDesig_id FROM designation WHERE LTRIM(RTRIM(vDesignation)) = ? ORDER BY Live DESC, nDesig_id",
            d,
        )
        row = cur.fetchone()
        if row:
            desig_id = row[0]
            # ensure it's Live
            cur.execute("UPDATE designation SET Live=1 WHERE nDesig_id=?", desig_id)
        else:
            cur.execute(
                "INSERT INTO designation (vDesignation, Live) OUTPUT INSERTED.nDesig_id VALUES (?, 1)",
                d,
            )
            desig_id = cur.fetchone()[0]
            inserted_desigs += 1
        name_to_id[d] = desig_id
    print(f"Distinct new designations: {len(distinct_desigs)}, inserted new master rows: {inserted_desigs}")

    # 3. Update EmployeeCompany.nDesig_id per employee
    updated = 0
    unmatched = []
    for empno, new_desig in pairs:
        desig_id = name_to_id[new_desig]
        cur.execute(
            """
            UPDATE ec
            SET ec.nDesig_id = ?
            FROM EmployeeCompany ec
            JOIN Employee e ON e.nEmp_id = ec.nEmp_id
            WHERE e.vEmpNo = ?
            """,
            desig_id, empno,
        )
        if cur.rowcount and cur.rowcount > 0:
            updated += 1
        else:
            unmatched.append(empno)

    print(f"Employees remapped: {updated}")
    if unmatched:
        print(f"UNMATCHED EmpNos ({len(unmatched)}): {unmatched}")

    conn.commit()

    # 4. Soft-delete designations not referenced by any Live employee
    cur.execute(
        """
        UPDATE designation
        SET Live = 0
        WHERE Live = 1
          AND nDesig_id NOT IN (
            SELECT DISTINCT ec.nDesig_id
            FROM EmployeeCompany ec
            JOIN Employee e ON e.nEmp_id = ec.nEmp_id
            WHERE e.Live = 1 AND ec.nDesig_id IS NOT NULL
          )
        """
    )
    retired = cur.rowcount
    conn.commit()
    print(f"Designations retired (Live=1 -> 0, unused): {retired}")

    # 5. After snapshot
    cur.execute("SELECT COUNT(*) FROM designation WHERE Live=1")
    after_live = cur.fetchone()[0]
    cur.execute(
        """
        SELECT COUNT(DISTINCT ec.nDesig_id)
        FROM EmployeeCompany ec JOIN Employee e ON e.nEmp_id=ec.nEmp_id WHERE e.Live=1
        """
    )
    used = cur.fetchone()[0]
    print(f"designation Live=1 after: {after_live}  (distinct used by active emps: {used})")

    print("\n--- Live designations after cleanup ---")
    cur.execute("SELECT vDesignation FROM designation WHERE Live=1 ORDER BY vDesignation")
    for row in cur.fetchall():
        print(f"  {row[0]}")

    conn.close()


if __name__ == "__main__":
    main()
