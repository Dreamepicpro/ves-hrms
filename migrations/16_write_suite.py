"""HR Dashboard write-operation suite (uses dummy employee TEST999).

Exercises every state-changing path the HR Dashboard offers:
  1. POST   /api/hr/employees                  -> create dummy employee
  2. PUT    /api/hr/employees/TEST999          -> update fields
  3. POST   /api/leaves                        -> dummy submits EL
  4. PUT    /api/hr/leaves/<id>/approve        -> HR approves
  5. POST   /api/leaves                        -> dummy submits LOP
  6. PUT    /api/hr/leaves/<id>/reject         -> HR rejects
  7. POST   /api/hr/attendance-regularisation  -> HR submits correction
  8. PUT    /api/hr/employees/TEST999/status   -> mark Inactive
  9. (cleanup happens in 17_cleanup_test_data.py — NOT here, leaves data behind for inspection)

Reports per-step pass/fail and prints DB state after each step.
"""
import json
import urllib.request
import urllib.error
from datetime import datetime, timedelta

import pyodbc
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token

BASE = "http://localhost:5000"
JWT_SECRET = "jwt-secret-change-in-prod"
CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)

DUMMY_EMP_ID = "TEST999"
DUMMY_USERNAME = "emp_test999"
DUMMY_PASSWORD = "Test@9999"


def db():
    return pyodbc.connect(CONN)


def mint(role):
    """Mint JWT for an existing user with the given role."""
    c = db(); cur = c.cursor()
    cur.execute(
        "SELECT TOP 1 username, employee_id, full_name, role, email "
        "FROM users WHERE role=? AND is_active=1 ORDER BY id", role
    )
    row = cur.fetchone(); c.close()
    if not row:
        raise SystemExit(f"No active {role} user found.")
    user = {"username": row[0], "employee_id": row[1], "full_name": row[2],
            "role": row[3], "email": row[4]}
    app = Flask(__name__); app.config["JWT_SECRET_KEY"] = JWT_SECRET
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=3); JWTManager(app)
    with app.app_context():
        return create_access_token(
            identity=user["username"],
            additional_claims={"role": user["role"], "name": user["full_name"],
                               "email": user["email"], "employee_id": user["employee_id"],
                               "session_id": f"smoke-write-{role}"},
        ), user


def mint_for_username(username):
    """Mint JWT for a specific username — used after creating dummy employee."""
    c = db(); cur = c.cursor()
    cur.execute("SELECT username, employee_id, full_name, role, email FROM users WHERE username=?", username)
    row = cur.fetchone(); c.close()
    if not row:
        raise SystemExit(f"User {username!r} not found.")
    app = Flask(__name__); app.config["JWT_SECRET_KEY"] = JWT_SECRET
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=3); JWTManager(app)
    with app.app_context():
        return create_access_token(
            identity=row[0],
            additional_claims={"role": row[3], "name": row[2], "email": row[4],
                               "employee_id": row[1], "session_id": "smoke-write-emp"},
        )


def latest_leave_id(employee_id, leave_type):
    """Workaround: POST /api/leaves returns leave_id=None. Look up the row we just inserted."""
    c = db(); cur = c.cursor()
    cur.execute("SELECT TOP 1 id FROM leave_applications WHERE employee_id=? AND leave_type=? ORDER BY id DESC",
                employee_id, leave_type)
    row = cur.fetchone(); c.close()
    return row[0] if row else None


def call(method, path, token, body=None):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}{path}", headers=headers, method=method, data=data)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            text = r.read().decode("utf-8", "replace")
            try: return r.status, json.loads(text)
            except Exception: return r.status, text
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try: return e.code, json.loads(text)
        except Exception: return e.code, text


def step(n, label):
    print(f"\n----- step {n}: {label} -----")


def assert_status(got, want, label):
    ok = got == want
    print(f"  [{'OK' if ok else 'FAIL'}] HTTP {got} (expected {want})  -- {label}")
    return ok


def db_count(sql, *params):
    c = db(); cur = c.cursor()
    cur.execute(sql, params); n = cur.fetchone()[0]; c.close()
    return n


def dump_dummy_state(cur):
    cur.execute("SELECT employee_id, username, full_name, role, is_active, account_status, employee_category, department FROM users WHERE employee_id=?", DUMMY_EMP_ID)
    u = cur.fetchone()
    print(f"  users:                 {dict(zip([d[0] for d in cur.description], u)) if u else 'none'}")
    cur.execute("SELECT id, leave_type, status, total_days, start_date, end_date FROM leave_applications WHERE employee_id=? ORDER BY id", DUMMY_EMP_ID)
    print(f"  leave_applications:    {[tuple(r) for r in cur.fetchall()]}")
    cur.execute("SELECT casual_leave, sick_leave, earned_leave FROM leave_balances WHERE employee_id=?", DUMMY_EMP_ID)
    print(f"  leave_balances:        {[tuple(r) for r in cur.fetchall()]}")
    cur.execute("SELECT action_type, action_by, leave_days FROM leave_history WHERE employee_id=? ORDER BY id", DUMMY_EMP_ID)
    print(f"  leave_history:         {[tuple(r) for r in cur.fetchall()]}")
    cur.execute("SELECT date, status, hours_worked FROM attendance WHERE employee_id=? ORDER BY date", DUMMY_EMP_ID)
    print(f"  attendance:            {[tuple(r) for r in cur.fetchall()]}")
    cur.execute("SELECT date, corrected_status, applied_by, reason FROM attendance_regularisation WHERE employee_id=? ORDER BY id", DUMMY_EMP_ID)
    print(f"  attendance_regular.:   {[tuple(r) for r in cur.fetchall()]}")


def main():
    print("=" * 70)
    print(f"WRITE SUITE — dummy employee {DUMMY_EMP_ID}")
    print("=" * 70)

    # Refuse to run if the dummy employee already exists
    if db_count("SELECT COUNT(*) FROM users WHERE employee_id=?", DUMMY_EMP_ID):
        raise SystemExit(f"{DUMMY_EMP_ID} already exists in users — run 17_cleanup_test_data.py first.")

    admin_token, admin_user = mint("Admin")
    print(f"Admin: {admin_user['username']!r}")

    today = datetime.now().date()
    start_d = (today + timedelta(days=7)).isoformat()
    end_d = (today + timedelta(days=7)).isoformat()
    lop_d = (today + timedelta(days=14)).isoformat()
    reg_date = (today - timedelta(days=2)).isoformat()  # past day, eligible

    results = []

    # 1. Create dummy
    step(1, "POST /api/hr/employees (create TEST999)")
    create_body = {
        "employee_id": DUMMY_EMP_ID,
        "full_name": "TEST DUMMY EMPLOYEE",
        "email": "test999@ves.local",
        "role": "Employee",
        "username": DUMMY_USERNAME,
        "password": DUMMY_PASSWORD,
        "department": "PRODUCTION",
        "position": "Test Engineer",
        "employee_category": "Staff",
        "shift": "1",
        "phone": "9999999999",
        "salary": 30000,
        "leave_balance": 12,
    }
    code, body = call("POST", "/api/hr/employees", admin_token, create_body)
    results.append(("create employee", assert_status(code, 201, str(body)[:120])))
    print(f"     -> {body}")

    # mint employee token now that user exists
    emp_token = mint_for_username(DUMMY_USERNAME)

    # WORKAROUND for pre-existing bug: create_employee doesn't init el_total/el_available
    # (the new EL-specific columns added later). Seed them so EL submission can pass.
    c = db(); cur = c.cursor()
    cur.execute("UPDATE leave_balances SET el_total=12, el_used=0, el_available=12 "
                "WHERE employee_id=? AND leave_year=?", DUMMY_EMP_ID, datetime.now().year)
    c.commit(); c.close()
    print("  (seeded el_total=12, el_available=12 for TEST999)")

    # 2. Update employee (change phone)
    step(2, "PUT /api/hr/employees/TEST999 (update phone)")
    code, body = call("PUT", f"/api/hr/employees/{DUMMY_EMP_ID}", admin_token, {"phone": "8888888888"})
    results.append(("update employee", assert_status(code, 200, str(body)[:120])))

    # 3. Employee submits EL
    step(3, "POST /api/leaves (EL by TEST999)")
    code, body = call("POST", "/api/leaves", emp_token, {
        "start_date": start_d, "end_date": end_d, "leave_type": "EL",
        "reason": "Smoke test — please reject if seen", "is_half_day": False,
    })
    el_ok = assert_status(code, 201, str(body)[:200])
    el_id = latest_leave_id(DUMMY_EMP_ID, "EL") if el_ok else None
    print(f"     -> body={body}; resolved leave_id={el_id}")
    results.append(("submit EL", el_ok))

    # 4. HR approves EL
    step(4, f"PUT /api/hr/leaves/{el_id}/approve")
    if el_id:
        code, body = call("PUT", f"/api/hr/leaves/{el_id}/approve", admin_token,
                          {"comments": "smoke test approval"})
        results.append(("approve EL", assert_status(code, 200, str(body)[:120])))
    else:
        results.append(("approve EL", False))

    # 5. Employee submits LOP
    step(5, "POST /api/leaves (LOP by TEST999)")
    code, body = call("POST", "/api/leaves", emp_token, {
        "start_date": lop_d, "end_date": lop_d, "leave_type": "LOP",
        "reason": "Smoke test — will reject", "is_half_day": False,
    })
    lop_ok = assert_status(code, 201, str(body)[:200])
    lop_id = latest_leave_id(DUMMY_EMP_ID, "LOP") if lop_ok else None
    print(f"     -> body={body}; resolved leave_id={lop_id}")
    results.append(("submit LOP", lop_ok))

    # 6. HR rejects LOP
    step(6, f"PUT /api/hr/leaves/{lop_id}/reject")
    if lop_id:
        code, body = call("PUT", f"/api/hr/leaves/{lop_id}/reject", admin_token,
                          {"comments": "smoke test rejection"})
        results.append(("reject LOP", assert_status(code, 200, str(body)[:120])))
    else:
        results.append(("reject LOP", False))

    # 7. HR submits attendance regularisation
    step(7, f"POST /api/hr/attendance-regularisation (TEST999, {reg_date})")
    code, body = call("POST", "/api/hr/attendance-regularisation", admin_token, {
        "employee_id": DUMMY_EMP_ID, "date": reg_date,
        "corrected_clock_in": "09:00", "corrected_clock_out": "18:00",
        "corrected_status": "Present", "reason": "smoke-test correction",
    })
    results.append(("regularisation", assert_status(code, 200, str(body)[:120])))

    # 8. Mark employee Inactive (PUT status)
    step(8, "PUT /api/hr/employees/TEST999/status (Inactive)")
    code, body = call("PUT", f"/api/hr/employees/{DUMMY_EMP_ID}/status", admin_token,
                      {"status": "Inactive"})
    results.append(("mark inactive", assert_status(code, 200, str(body)[:120])))

    # Final state dump
    print("\n----- final DB state for TEST999 -----")
    c = db(); cur = c.cursor()
    dump_dummy_state(cur); c.close()

    # Cross-check via API
    print("\n----- cross-check via API -----")
    code, body = call("GET", "/api/hr/leaves?status=Approved&employee_id=" + DUMMY_EMP_ID, admin_token)
    print(f"  approved leaves:     {body.get('leaves') if isinstance(body, dict) else body}")
    code, body = call("GET", "/api/hr/leaves?status=Rejected&employee_id=" + DUMMY_EMP_ID, admin_token)
    print(f"  rejected leaves:     {body.get('leaves') if isinstance(body, dict) else body}")
    code, body = call("GET", "/api/hr/attendance-regularisation?employee_id=" + DUMMY_EMP_ID, admin_token)
    print(f"  regularisations:     {body.get('records') if isinstance(body, dict) else body}")

    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    p = sum(1 for _, ok in results if ok); f = len(results) - p
    for label, ok in results:
        print(f"  [{'OK' if ok else 'FAIL'}] {label}")
    print(f"\nOverall: {p} pass, {f} fail")
    print(f"\n>>> Dummy data left in DB. Run migrations/17_cleanup_test_data.py to remove. <<<")


if __name__ == "__main__":
    main()
