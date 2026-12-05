"""Smoke for the 29-05-2026 requirement changes:
  Req1 designations cleaned (39 Live, all used)
  Req3 salary auto-calc endpoint behaviour (create employee TEST900 from gross)
  Req4 hostels lookup = exactly the 2 Excel hostels
  Req5 shift-summary endpoint
  Req7 attendance-regularisation roster = all 169
  Req8 9 category salary reports (covered by 15, re-checked here lightly)
Cleans up TEST900 at the end.
"""
import json
import os
import urllib.request
import urllib.error
from datetime import datetime, timedelta

import pyodbc
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token

BASE = f"http://localhost:{os.environ.get('FLASK_PORT', '5000')}"
JWT_SECRET = "jwt-secret-change-in-prod"
CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)
DUMMY = "TEST900"


def db():
    return pyodbc.connect(CONN)


def mint():
    c = db(); cur = c.cursor()
    cur.execute("SELECT TOP 1 username, employee_id, full_name, role, email FROM users WHERE role='Admin' AND is_active=1")
    u = cur.fetchone(); c.close()
    app = Flask(__name__); app.config["JWT_SECRET_KEY"] = JWT_SECRET
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=3); JWTManager(app)
    with app.app_context():
        return create_access_token(identity=u[0], additional_claims={
            "role": u[3], "name": u[2], "email": u[4], "employee_id": u[1], "session_id": "smoke25"})


def call(method, path, token, body=None):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}{path}", headers=headers, method=method, data=data)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            t = r.read().decode("utf-8", "replace")
            try: return r.status, json.loads(t)
            except Exception: return r.status, t
    except urllib.error.HTTPError as e:
        t = e.read().decode("utf-8", "replace")
        try: return e.code, json.loads(t)
        except Exception: return e.code, t


def step(n, s): print(f"\n----- step {n}: {s} -----")


def main():
    print("=" * 70); print("New requirements smoke (29-05-2026)"); print("=" * 70)
    tok = mint()
    results = []

    # Pre-clean dummy
    c = db(); cur = c.cursor()
    cur.execute("DELETE FROM leave_balances WHERE employee_id=?", DUMMY)
    cur.execute("DELETE FROM users WHERE employee_id=?", DUMMY)
    c.commit(); c.close()

    # Req1 — designations
    step(1, "Req1: designation master Live=1 == distinct used by active emps")
    c = db(); cur = c.cursor()
    cur.execute("SELECT COUNT(*) FROM designation WHERE Live=1")
    live = cur.fetchone()[0]
    cur.execute("""SELECT COUNT(DISTINCT ec.nDesig_id) FROM EmployeeCompany ec
                   JOIN Employee e ON e.nEmp_id=ec.nEmp_id WHERE e.Live=1""")
    used = cur.fetchone()[0]
    c.close()
    ok = (live == used and live > 0)
    print(f"  Live={live}, used={used}  [{'OK' if ok else 'FAIL'}]")
    results.append(("Req1 designations clean", ok))

    # Req4 — hostels lookup == 2 Excel hostels
    step(2, "Req4: /api/hr/lookup/hostels == exactly the 2 Excel hostels")
    code, body = call("GET", "/api/hr/lookup/hostels", tok)
    names = sorted([h['name'].strip() for h in body.get('hostels', [])]) if isinstance(body, dict) else []
    expected = sorted(['Boys Hostel - Kaduvettipalayam', 'Boys Hostel - VES'])
    ok = (code == 200 and names == expected)
    print(f"  HTTP {code}, hostels={names}  [{'OK' if ok else 'FAIL'}]")
    results.append(("Req4 hostels", ok))

    # Req7 — regularisation roster == all 169 active
    step(3, "Req7: regularisation roster returns all active employees")
    today = datetime.now().strftime('%Y-%m-%d')
    code, body = call("GET", f"/api/hr/attendance-regularisation/roster?date={today}", tok)
    cnt = body.get('count') if isinstance(body, dict) else 0
    c = db(); cur = c.cursor()
    cur.execute("SELECT COUNT(*) FROM users WHERE role='Employee' AND is_active=1")
    active = cur.fetchone()[0]; c.close()
    ok = (code == 200 and cnt == active and cnt >= 169)
    print(f"  HTTP {code}, roster count={cnt}, active users={active}  [{'OK' if ok else 'FAIL'}]")
    results.append(("Req7 roster all employees", ok))

    # Req5 — shift summary
    step(4, "Req5: shift-summary totals == active employee count")
    code, body = call("GET", f"/api/hr/attendance/shift-summary?date={today}", tok)
    ok = (code == 200 and isinstance(body, dict) and body.get('totals', {}).get('total') == active
          and isinstance(body.get('shifts'), list) and len(body['shifts']) >= 1)
    if ok:
        print(f"  HTTP {code}, shifts={len(body['shifts'])}, totals={body['totals']}")
    else:
        print(f"  HTTP {code}, body={str(body)[:160]}")
    results.append(("Req5 shift summary", ok))

    # Req8 — 9 category reports return 200 (full count check is in smoke 15)
    step(5, "Req8: all 9 category report types return HTTP 200")
    reports = ['management_salary','naps_salary','naps_ot','staff_salary','staff_ot',
               'trainee_salary','trainee_ot','workmen_salary','workmen_ot']
    all_ok = True
    for rt in reports:
        code, body = call("GET", f"/api/salary-reports?report_type={rt}&year=2026&month=3", tok)
        n = body.get('total_records') if isinstance(body, dict) else '?'
        line_ok = (code == 200)
        all_ok = all_ok and line_ok
        print(f"   {rt:18} HTTP {code}, rows={n}  [{'OK' if line_ok else 'FAIL'}]")
    results.append(("Req8 nine reports 200", all_ok))

    # Req3 — create employee from gross -> server computes derived
    step(6, "Req3: create TEST900 with gross=10000 -> server-derived salary fields")
    code, body = call("POST", "/api/hr/employees", tok, {
        "employee_id": DUMMY, "full_name": "SALARY CALC TEST", "email": "test900@ves.local",
        "role": "Employee", "username": "emp_test900", "password": "Test@9000",
        "department": "PRODUCTION", "employee_category": "Staff", "shift": "1",
        "gross_salary": 10000,
    })
    ok_create = (code == 201)
    print(f"  create HTTP {code}")
    # Verify stored derived values match the Excel sample for gross=10000:
    #   per-day=385, net=9152, pf=780, esi=68, ctc=11906
    c = db(); cur = c.cursor()
    cur.execute("SELECT gross_salary, salary, net_pay, pf_contribution, esi_contribution, ctc, salary_per_hour FROM users WHERE employee_id=?", DUMMY)
    row = cur.fetchone(); c.close()
    if row:
        g, sal, net, pf, esi, ctc, oth = [float(x) if x is not None else None for x in row]
        print(f"  stored: gross={g}, per_day={sal}, net={net}, pf={pf}, esi={esi}, ctc={ctc}, ot/hr={oth}")
        # esi_contribution = EMPLOYER ESI (col N, 3.25%) = 293; employee ESI (68) is inside net.
        checks = {
            'gross=10000': g == 10000, 'per_day=385': sal == 385, 'net=9152': net == 9152,
            'pf=780': pf == 780, 'esi_contribution=293': esi == 293, 'ctc=11906': ctc == 11906, 'ot/hr=48': oth == 48,
        }
        for k, v in checks.items():
            print(f"     {k}: {'OK' if v else 'FAIL'}")
        ok_calc = all(checks.values())
    else:
        ok_calc = False
        print("  [FAIL] TEST900 not found after create")
    results.append(("Req3 salary auto-calc", ok_create and ok_calc))

    # Cleanup dummy
    step(7, "Cleanup TEST900")
    c = db(); cur = c.cursor()
    cur.execute("DELETE FROM leave_balances WHERE employee_id=?", DUMMY)
    cur.execute("DELETE FROM users WHERE employee_id=?", DUMMY)
    c.commit()
    cur.execute("SELECT COUNT(*) FROM users WHERE employee_id=?", DUMMY)
    rem = cur.fetchone()[0]; c.close()
    print(f"  remaining TEST900 rows: {rem}")
    results.append(("cleanup", rem == 0))

    print("\n" + "=" * 70); print("SUMMARY")
    p = sum(1 for _, ok in results if ok); f = len(results) - p
    for label, ok in results:
        print(f"  [{'OK' if ok else 'FAIL'}] {label}")
    print(f"\nOverall: {p} pass, {f} fail")


if __name__ == "__main__":
    main()
