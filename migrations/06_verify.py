"""Phase 7 verification: connect via the app's connection module and assert
the migration produced the expected end state."""
import sys
import os

# Ensure we use the app's actual Db_connection (now points at gla_hr_master)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.Db_connection import get_db_connection, get_ehr_db_connection  # noqa: E402


def assert_eq(label, actual, expected):
    flag = "OK " if actual == expected else "FAIL"
    print(f"  [{flag}] {label}: {actual} (expected {expected})")
    return actual == expected


def assert_in(label, actual, expected_set):
    flag = "OK " if actual in expected_set else "FAIL"
    print(f"  [{flag}] {label}: {actual} (expected in {expected_set})")
    return actual in expected_set


def main():
    print("--- Connection check (both helpers should hit gla_hr_master) ---")
    c1 = get_db_connection()
    c2 = get_ehr_db_connection()
    assert c1 is not None, "get_db_connection returned None"
    assert c2 is not None, "get_ehr_db_connection returned None"

    cur = c1.cursor()
    cur.execute("SELECT DB_NAME() AS db_name")
    print(f"  get_db_connection -> DB_NAME() = {cur.fetchone()['db_name']}")

    cur2 = c2.cursor()
    cur2.execute("SELECT DB_NAME() AS db_name")
    print(f"  get_ehr_db_connection -> DB_NAME() = {cur2.fetchone()['db_name']}")

    def scalar(sql):
        cur.execute(sql)
        row = cur.fetchone()
        return next(iter(row.values()))

    print("\n--- Rowcount assertions ---")
    assert_eq("Employee count", scalar("SELECT COUNT(*) AS n FROM Employee"), 169)
    assert_eq("Eview count (live)", scalar("SELECT COUNT(*) AS n FROM Eview"), 169)
    assert_eq("users (Admin/HR/MD) preserved",
              scalar("SELECT COUNT(*) AS n FROM users WHERE role IN ('Admin','HR','MD')"), 8)
    n_emp = scalar("SELECT COUNT(*) AS n FROM users WHERE role='Employee'")
    print(f"  [INFO] users (Employee role) = {n_emp} (out of 169 EmpNos kept)")
    assert_eq("Live departments", scalar("SELECT COUNT(*) AS n FROM Department WHERE Live=1"), 12)
    assert_eq("Live categories", scalar("SELECT COUNT(*) AS n FROM Category WHERE Live=1"), 5)
    assert_eq("Live divisions", scalar("SELECT COUNT(*) AS n FROM Division WHERE Live=1"), 3)
    print(f"  [INFO] Live shifts = {scalar('SELECT COUNT(*) AS n FROM Shift WHERE Live=1')}")

    def list_col(sql, col):
        cur.execute(sql)
        return [r[col] for r in cur.fetchall()]

    print("\n--- Master values (sanity check) ---")
    print(f"  Departments (live): {list_col('SELECT vDepartment AS v FROM Department WHERE Live=1 ORDER BY vDepartment', 'v')}")
    print(f"  Categories (live):  {list_col('SELECT vCategory AS v FROM Category WHERE Live=1 ORDER BY vCategory', 'v')}")
    print(f"  Divisions (live):   {list_col('SELECT vDivision AS v FROM Division WHERE Live=1 ORDER BY vDivision', 'v')}")
    print(f"  Shifts (live):      {list_col('SELECT vShift AS v FROM Shift WHERE Live=1 ORDER BY vShift', 'v')}")

    print("\n--- Spot checks (Eview reflects new master values) ---")
    for emp in ('1034', '1001', '101', '3007'):
        cur.execute(
            """
            SELECT TOP 1 vEmpNo, vName, vDepartment, vDesignation, vCategory, vDivision
            FROM Eview WHERE vEmpNo = ?
            """,
            (emp,),
        )
        row = cur.fetchone()
        if row:
            print(f"  EmpNo={row['vEmpNo']:6} {row['vName']:25} Dept={row['vDepartment']:25} Desig={row['vDesignation']:30} Cat={row['vCategory']:14} Div={row['vDivision']}")
        else:
            print(f"  EmpNo={emp} NOT FOUND")

    c1.close()
    c2.close()
    print("\n--- Verification complete ---")


if __name__ == "__main__":
    main()
