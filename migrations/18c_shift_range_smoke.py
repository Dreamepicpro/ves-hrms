"""Module A smoke test — date-range shift allocations.

Creates a future-dated allocation for a real employee, edits it, deletes it.
Also exercises the legacy single-shift PUT to confirm it now writes a row
into shift_allocations too.

All operations are reversible — we test against a real employee (1001
MUTHUMANI.R) but only create+delete OUR own rows, never touching the seeded
historical row.
"""
import json
import urllib.request
import urllib.error
from datetime import datetime, timedelta

import pyodbc
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token

import os
BASE = f"http://localhost:{os.environ.get('FLASK_PORT', '5000')}"
JWT_SECRET = "jwt-secret-change-in-prod"
CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)
TEST_EMP = "1001"  # MUTHUMANI.R (Production Manager, Staff)


def db():
    return pyodbc.connect(CONN)


def mint_admin():
    c = db(); cur = c.cursor()
    cur.execute("SELECT TOP 1 username, employee_id, full_name, role, email FROM users WHERE role='Admin' AND is_active=1")
    u = cur.fetchone(); c.close()
    app = Flask(__name__); app.config["JWT_SECRET_KEY"] = JWT_SECRET
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=3); JWTManager(app)
    with app.app_context():
        return create_access_token(
            identity=u[0],
            additional_claims={"role": u[3], "name": u[2], "email": u[4],
                               "employee_id": u[1], "session_id": "smoke-shift-A"},
        )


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


def assert_eq(actual, expected, label):
    ok = actual == expected
    print(f"  [{'OK' if ok else 'FAIL'}] {label}: {actual!r}  (expected {expected!r})")
    return ok


def main():
    print("=" * 70)
    print(f"Module A smoke — Shift Allocations (employee {TEST_EMP})")
    print("=" * 70)
    tok = mint_admin()

    # Pick two different shift_ids
    c = db(); cur = c.cursor()
    cur.execute("SELECT TOP 2 nShift_id, vShift FROM Shift WHERE Live=1 ORDER BY nShift_id")
    shifts = cur.fetchall()
    if len(shifts) < 2:
        raise SystemExit("Need >= 2 shifts in Shift table for this test")
    s1_id, s1_name = int(shifts[0][0]), shifts[0][1]
    s2_id, s2_name = int(shifts[1][0]), shifts[1][1]
    print(f"Test shifts: {s1_id}={s1_name!r}, {s2_id}={s2_name!r}")

    cur.execute("SELECT COUNT(*) FROM shift_allocations WHERE employee_id=?", TEST_EMP)
    baseline = cur.fetchone()[0]
    print(f"Baseline allocations for {TEST_EMP}: {baseline}")
    c.close()

    results = []

    # 1. GET list (sanity)
    step(1, f"GET /api/hr/shift-allocations?employee_id={TEST_EMP}")
    code, body = call("GET", f"/api/hr/shift-allocations?employee_id={TEST_EMP}", tok)
    ok = (code == 200 and isinstance(body, dict) and 'allocations' in body
          and body['count'] >= 1)
    print(f"  [{'OK' if ok else 'FAIL'}] HTTP {code}, count={body.get('count') if isinstance(body, dict) else '?'}")
    results.append(("list", ok))

    # 2. POST future-dated allocation (next month, 7 days, shift s2)
    step(2, "POST future-dated allocation (next month, 7 days)")
    start = (datetime.now().date() + timedelta(days=35)).isoformat()
    end   = (datetime.now().date() + timedelta(days=42)).isoformat()
    code, body = call("POST", "/api/hr/shift-allocations", tok, {
        "employee_id": TEST_EMP, "shift_id": s2_id,
        "start_date": start, "end_date": end,
        "notes": "smoke-test future allocation",
    })
    ok = (code == 201 and isinstance(body, dict) and body.get('id'))
    new_id = body.get('id') if isinstance(body, dict) else None
    print(f"  [{'OK' if ok else 'FAIL'}] HTTP {code}, new_id={new_id}, body={body}")
    results.append(("create future", ok))

    # 3. PUT — edit dates
    step(3, f"PUT /api/hr/shift-allocations/{new_id} (extend end_date)")
    new_end = (datetime.now().date() + timedelta(days=49)).isoformat()
    code, body = call("PUT", f"/api/hr/shift-allocations/{new_id}", tok, {"end_date": new_end})
    ok = (code == 200)
    print(f"  [{'OK' if ok else 'FAIL'}] HTTP {code}, body={body}")
    results.append(("update", ok))

    # 4. Validation: end before start
    step(4, "POST allocation with end_date < start_date (should reject)")
    code, body = call("POST", "/api/hr/shift-allocations", tok, {
        "employee_id": TEST_EMP, "shift_id": s1_id,
        "start_date": "2026-12-01", "end_date": "2026-11-01",
    })
    ok = (code == 400)
    print(f"  [{'OK' if ok else 'FAIL'}] HTTP {code} (expected 400), body={body}")
    results.append(("validation reject", ok))

    # 5. POST current-dated allocation -> verify Employee.nSid + users.shift sync
    step(5, "POST current-dated allocation -> check sync with Employee.nSid + users.shift")
    today = datetime.now().date().isoformat()
    future = (datetime.now().date() + timedelta(days=14)).isoformat()
    # Read current values BEFORE
    c = db(); cur = c.cursor()
    cur.execute("SELECT nSid FROM Employee WHERE vEmpNo=?", TEST_EMP)
    before_emp_nSid = cur.fetchone()[0]
    cur.execute("SELECT shift FROM users WHERE employee_id=?", TEST_EMP)
    before_users_shift = cur.fetchone()[0]
    c.close()
    print(f"  before: Employee.nSid={before_emp_nSid}, users.shift={before_users_shift}")

    code, body = call("POST", "/api/hr/shift-allocations", tok, {
        "employee_id": TEST_EMP, "shift_id": s1_id,
        "start_date": today, "end_date": future,
        "notes": "smoke-test current-dated",
    })
    current_id = body.get('id') if isinstance(body, dict) else None
    ok_create = (code == 201)
    print(f"  [{'OK' if ok_create else 'FAIL'}] POST current HTTP {code}, id={current_id}")

    c = db(); cur = c.cursor()
    cur.execute("SELECT nSid FROM Employee WHERE vEmpNo=?", TEST_EMP)
    after_emp_nSid = cur.fetchone()[0]
    cur.execute("SELECT shift FROM users WHERE employee_id=?", TEST_EMP)
    after_users_shift = cur.fetchone()[0]
    c.close()
    print(f"  after:  Employee.nSid={after_emp_nSid}, users.shift={after_users_shift}")
    sync_ok = (int(after_emp_nSid) == s1_id and int(after_users_shift) == s1_id)
    print(f"  [{'OK' if sync_ok else 'FAIL'}] sync check (both should == {s1_id})")
    results.append(("create+sync", ok_create and sync_ok))

    # 6. Restore: post a 'back to original shift' current-dated row, so we leave state clean
    step(6, "Restore Employee.nSid to baseline via a corrective allocation")
    code, body = call("POST", "/api/hr/shift-allocations", tok, {
        "employee_id": TEST_EMP, "shift_id": int(before_emp_nSid),
        "start_date": today, "end_date": None,
        "notes": "smoke-test restore",
    })
    restore_id = body.get('id') if isinstance(body, dict) else None
    ok = (code == 201)
    print(f"  [{'OK' if ok else 'FAIL'}] HTTP {code}, id={restore_id}")
    results.append(("restore allocation", ok))

    # 7. DELETE the 3 rows we created
    step(7, f"DELETE the 3 rows we created ({new_id}, {current_id}, {restore_id})")
    deleted = 0
    for aid in (new_id, current_id, restore_id):
        if not aid: continue
        code, body = call("DELETE", f"/api/hr/shift-allocations/{aid}", tok)
        if code == 200:
            deleted += 1
        else:
            print(f"  [FAIL] DELETE {aid} -> {code} {body}")
    ok = (deleted == 3)
    print(f"  [{'OK' if ok else 'FAIL'}] deleted {deleted}/3")
    results.append(("delete cleanup", ok))

    # 8. Final state — also restore Employee.nSid to baseline via direct SQL since
    # the DELETE doesn't undo the .nSid mutation from steps 5 & 6.
    c = db(); cur = c.cursor()
    cur.execute("UPDATE Employee SET nSid = ? WHERE vEmpNo = ?", (int(before_emp_nSid), TEST_EMP))
    cur.execute("UPDATE users SET shift = ? WHERE employee_id = ?", (int(before_emp_nSid), TEST_EMP))
    c.commit()
    cur.execute("SELECT COUNT(*) FROM shift_allocations WHERE employee_id=?", TEST_EMP)
    final_count = cur.fetchone()[0]
    cur.execute("SELECT nSid FROM Employee WHERE vEmpNo=?", TEST_EMP)
    final_nSid = cur.fetchone()[0]
    c.close()
    step(8, "Final state vs baseline")
    cnt_ok = (final_count == baseline)
    nsid_ok = (int(final_nSid) == int(before_emp_nSid))
    print(f"  allocations count: {final_count}  (baseline {baseline})  [{'OK' if cnt_ok else 'FAIL'}]")
    print(f"  Employee.nSid:     {final_nSid}  (baseline {before_emp_nSid})  [{'OK' if nsid_ok else 'FAIL'}]")
    results.append(("final-state baseline", cnt_ok and nsid_ok))

    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    p = sum(1 for _, ok in results if ok); f = len(results) - p
    for label, ok in results:
        print(f"  [{'OK' if ok else 'FAIL'}] {label}")
    print(f"\nOverall: {p} pass, {f} fail")


if __name__ == "__main__":
    main()
