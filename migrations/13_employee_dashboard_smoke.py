"""Employee Dashboard end-to-end smoke test.

Mints a JWT for an Employee user (one of the 169 kept) and hits every GET
endpoint each Employee-dashboard tab calls. Reports per-tab pass/fail.
"""
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, timedelta

import pyodbc
from flask import Flask
import os
from flask_jwt_extended import JWTManager, create_access_token

BASE = f"http://localhost:{os.environ.get('FLASK_PORT', '5000')}"
JWT_SECRET = "jwt-secret-change-in-prod"
CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)


def get_employee_user():
    c = pyodbc.connect(CONN); cur = c.cursor()
    cur.execute(
        "SELECT TOP 1 username, employee_id, full_name, role, email "
        "FROM users WHERE role='Employee' AND is_active=1 "
        "AND employee_id IN (SELECT vEmpNo FROM Eview WHERE Live=1) "
        "ORDER BY id"
    )
    r = cur.fetchone(); c.close()
    if not r: raise SystemExit("No active Employee user with Eview entry found")
    return {"username": r[0], "employee_id": r[1], "full_name": r[2], "role": r[3], "email": r[4]}


def mint_token(user):
    app = Flask(__name__); app.config["JWT_SECRET_KEY"] = JWT_SECRET
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=3); JWTManager(app)
    with app.app_context():
        return create_access_token(
            identity=user["username"],
            additional_claims={
                "role": user["role"], "name": user["full_name"], "email": user["email"],
                "employee_id": user["employee_id"], "session_id": "smoke-emp",
            },
        )


def hit(path, token):
    req = urllib.request.Request(f"{BASE}{path}", headers={"Authorization": f"Bearer {token}"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, time.time()-t0, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, time.time()-t0, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, time.time()-t0, str(e)


def summarize(text):
    try:
        d = json.loads(text)
    except Exception:
        return text[:120].replace("\n", " ")
    if isinstance(d, dict):
        for k in ("holidays","leaves","leave_history","history","records",
                  "documents","punch_records","summary","meal_tokens",
                  "balance","status","success","data","items","employees",
                  "today","attendance"):
            v = d.get(k)
            if isinstance(v, list):
                return f"{k}={len(v)}"
            if isinstance(v, dict):
                return f"{k}=dict({len(v)} keys)"
        return f"keys={list(d.keys())[:6]}"
    if isinstance(d, list):
        return f"list({len(d)})"
    return str(d)[:120]


def main():
    user = get_employee_user()
    print(f"Test employee: {user['username']!r} emp={user['employee_id']!r} {user['full_name']!r}")
    tok = mint_token(user)
    today_year = datetime.now().year

    TABS = {
        "Overview": [
            "/api/leaves/balance",
            "/api/attendance/today",
            f"/api/holidays?year={today_year}",
            "/api/meal-tokens/today",
            "/api/employee/category",
            f"/api/employees/{user['employee_id']}/shift",
        ],
        "Leave Request": [
            "/api/leaves",
            "/api/leaves/balance",
        ],
        "Leave History": [
            "/api/leaves/history",
        ],
        "Document Upload": [
            "/api/employee/documents",
        ],
        "Track Attendance": [
            "/api/punch-records?limit=500",
            "/api/punch-records/summary",
            "/api/attendance/today",
        ],
        "Custom Requests / Meal Tokens": [
            "/api/meal-tokens/today",
            "/api/meal-tokens/history?days=30",
        ],
    }

    passes = fails = 0
    summary = {}
    for tab, paths in TABS.items():
        print(f"\n=== {tab} ({len(paths)} endpoints) ===")
        p = f = 0
        for path in paths:
            status, dt, body = hit(path, tok)
            tag = "[200]" if status == 200 else f"[{status}]"
            line = f"  {tag} {dt*1000:5.0f}ms  {path:55}"
            if status == 200:
                line += f"  ->  {summarize(body)}"; p += 1; passes += 1
            else:
                line += f"  FAIL  {summarize(body)}"; f += 1; fails += 1
            print(line)
        summary[tab] = (p, f)

    print("\n" + "=" * 60)
    print("SUMMARY")
    for tab, (p, f) in summary.items():
        flag = "OK  " if f == 0 else "FAIL"
        print(f"  [{flag}] {tab:32} {p}/{p+f} pass")
    print(f"\nOverall: {passes} pass, {fails} fail")


if __name__ == "__main__":
    main()
