"""Salary Reports smoke: hit /api/salary-reports for every report_type the
UI exposes, against the latest fully-populated month (2026-03), and assert
each one returns the expected category-aligned row count.
"""
import json
import urllib.request
import urllib.error
from datetime import timedelta

import os
import pyodbc
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token

BASE = f"http://localhost:{os.environ.get('FLASK_PORT', '5000')}"
JWT_SECRET = "jwt-secret-change-in-prod"
CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)


def mint_token():
    c = pyodbc.connect(CONN); cur = c.cursor()
    cur.execute("SELECT TOP 1 username, employee_id, full_name, role, email FROM users WHERE role='Admin' AND is_active=1")
    u = cur.fetchone(); c.close()
    app = Flask(__name__); app.config["JWT_SECRET_KEY"] = JWT_SECRET
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=3); JWTManager(app)
    with app.app_context():
        return create_access_token(
            identity=u[0],
            additional_claims={"role": u[3], "name": u[2], "email": u[4],
                               "employee_id": u[1], "session_id": "smoke-sal"},
        )


def get(path, token):
    req = urllib.request.Request(f"{BASE}{path}",
                                 headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def main():
    tok = mint_token()
    YEAR, MONTH = 2026, 3  # fully populated month: 169 ESalary rows
    EXPECTED = {
        # report_type        -> (expected count, label)  -- the canonical 9 (HR doc 29-05-2026)
        "management_salary": (4,   "Management category"),
        "naps_salary":       (1,   "NAPS Trainee category"),
        "naps_ot":           (1,   "NAPS Trainee category"),
        "staff_salary":      (46,  "Staff category"),
        "staff_ot":          (46,  "Staff category"),
        "trainee_salary":    (69,  "Trainee category"),
        "trainee_ot":        (69,  "Trainee category"),
        "workmen_salary":    (49,  "WorkMen category"),
        "workmen_ot":        (49,  "WorkMen category"),
    }
    print(f"Period {YEAR}-{MONTH:02d}; expected category counts:")
    for rt, (n, lbl) in EXPECTED.items():
        print(f"  {rt:18}  -> {n:4}  ({lbl})")
    print()

    pp = ff = 0
    for rt, (expect, _lbl) in EXPECTED.items():
        status, body = get(f"/api/salary-reports?report_type={rt}&year={YEAR}&month={MONTH}", tok)
        if status != 200 or not isinstance(body, dict):
            print(f"  [FAIL] {rt:18}  HTTP {status}  {str(body)[:100]}")
            ff += 1; continue
        n = body.get("total_records", 0)
        ok = (n == expect)
        flag = "OK" if ok else "FAIL"
        print(f"  [{flag}] {rt:18}  rows={n:4}  expected={expect:4}")
        if ok: pp += 1
        else:  ff += 1

    print(f"\nOverall: {pp} pass, {ff} fail")


if __name__ == "__main__":
    main()
