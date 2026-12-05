"""
Post-Phase-5 cleanup: Phase 5 used existing eHR designation IDs when an
Excel name matched case-insensitively (e.g. Excel "Managing Director" ->
existing "MANAGING DIRECTOR"). The IDs are correct but the displayed text
keeps the old casing. This script rewrites those rows to the Excel casing
and reports what changed.
"""
import os
import sys

import openpyxl
import pyodbc

HERE = os.path.dirname(os.path.abspath(__file__))
EXCEL_PATH = os.path.join(HERE, "..", "New & Existing (2).xlsx")
CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)


def read_excel_designations():
    wb = openpyxl.load_workbook(EXCEL_PATH, data_only=True)
    ws = wb["Sheet1"]
    seen = set()
    for r in ws.iter_rows(values_only=True):
        if not r or r[0] == "S.No " or r[1] is None:
            continue
        if len(r) > 8 and r[8]:
            seen.add(str(r[8]).strip())
    return seen


def main():
    excel_designations = read_excel_designations()
    print(f"Loaded {len(excel_designations)} distinct new-designation names from Excel")

    conn = pyodbc.connect(CONN, autocommit=False)
    cur = conn.cursor()

    cur.execute(
        "IF OBJECT_ID('tempdb..#stage_desig') IS NOT NULL DROP TABLE #stage_desig;"
        "CREATE TABLE #stage_desig (excel_name NVARCHAR(200) PRIMARY KEY);"
    )
    cur.executemany(
        "INSERT INTO #stage_desig (excel_name) VALUES (?)",
        [(d,) for d in excel_designations],
    )

    # Find designations whose text differs from Excel (case mismatch only)
    cur.execute(
        """
        SELECT d.nDesig_id, d.vDesignation, s.excel_name
        FROM designation d
        JOIN #stage_desig s
          ON LTRIM(RTRIM(d.vDesignation)) = LTRIM(RTRIM(s.excel_name))
         AND d.vDesignation COLLATE Latin1_General_CS_AS <> s.excel_name COLLATE Latin1_General_CS_AS
        """
    )
    mismatches = cur.fetchall()
    if not mismatches:
        print("No casing mismatches; nothing to do.")
        conn.close()
        return

    print(f"\n{len(mismatches)} designation rows have case mismatches:")
    for r in mismatches:
        print(f"  id={r[0]:4}  '{r[1]}'  ->  '{r[2]}'")

    cur.execute(
        """
        UPDATE d
        SET d.vDesignation = s.excel_name
        FROM designation d
        JOIN #stage_desig s
          ON LTRIM(RTRIM(d.vDesignation)) = LTRIM(RTRIM(s.excel_name))
         AND d.vDesignation COLLATE Latin1_General_CS_AS <> s.excel_name COLLATE Latin1_General_CS_AS
        """
    )
    print(f"\nUpdated {cur.rowcount} rows.")
    conn.commit()
    conn.close()


if __name__ == "__main__":
    main()
