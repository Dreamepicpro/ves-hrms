"""Verify dropdown contents + filter compatibility for HR + Employee dashboards.

Checks:
  1. Every dropdown endpoint returns the post-migration values
  2. ves_hrms-side denormalized text columns on `users` still hold the OLD
     names (would cause filter mismatches if HR dashboard filters on them).
  3. Exercise one filter per dropdown ("/api/hr/employees/search?dept=...")
     to confirm the filter param actually works against the data.
"""
import json
import urllib.request
import urllib.error
from datetime import timedelta

import pyodbc
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token

BASE = "http://localhost:5000"
JWT_SECRET = "jwt-secret-change-in-prod"
CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)


def mint_token():
    c = pyodbc.connect(CONN)
    cur = c.cursor()
    cur.execute("SELECT TOP 1 username, employee_id, full_name, role, email FROM users WHERE role='Admin' AND is_active=1")
    user = cur.fetchone()
    c.close()
    app = Flask(__name__); app.config["JWT_SECRET_KEY"] = JWT_SECRET
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=3); JWTManager(app)
    with app.app_context():
        return create_access_token(
            identity=user[0],
            additional_claims={"role": user[3], "name": user[2], "email": user[4],
                               "employee_id": user[1], "session_id": "smoke"},
        )


def get(path, token):
    req = urllib.request.Request(f"{BASE}{path}", headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def main():
    token = mint_token()
    c = pyodbc.connect(CONN); cur = c.cursor()

    print("=" * 65)
    print("PART 1: master/lookup dropdown contents (the values employees see)")
    print("=" * 65)
    DROPDOWNS = [
        ("/api/hr/master/departments",   "departments",   "department_name"),
        ("/api/hr/master/designations",  "designations",  "designation_name"),
        ("/api/hr/master/divisions",     "divisions",     "division_name"),
        ("/api/hr/master/branches",      "branches",      "branch_name"),
        ("/api/hr/lookup/categories",    "categories",    "category_name"),
        ("/api/hr/lookup/blood-groups",  "blood_groups",  "blood_group"),
        ("/api/hr/lookup/shifts",        "shifts",        "shift_name"),
        ("/api/hr/lookup/grades",        "grades",        "grade_name"),
        ("/api/hr/lookup/levels",        "levels",        "level_name"),
        ("/api/hr/lookup/sections",      "sections",      "section_name"),
        ("/api/hr/lookup/job-roles",     "job_roles",     "job_role_name"),
    ]
    for path, key, _name_field in DROPDOWNS:
        status, body = get(path, token)
        if status != 200:
            print(f"  [FAIL] {path}: {status}"); continue
        items = body.get(key, [])
        names = []
        for it in items:
            for k in ("department_name", "designation_name", "division_name", "branch_name",
                      "category_name", "blood_group", "shift_name", "grade_name", "level_name",
                      "section_name", "job_role_name", "name", "vDesignation"):
                if k in it:
                    names.append(it[k]); break
        print(f"  {path:40} ({len(items):3} items): {names[:14]}{' ...' if len(items) > 14 else ''}")

    print("\n" + "=" * 65)
    print("PART 2: stale text columns on users (would break TEXT-based filters)")
    print("=" * 65)
    # Distinct values of denormalized text columns on users for kept employees
    for col in ("department", "position", "division", "section_name", "grade_name",
                "level_name", "branch_name", "job_role_name"):
        try:
            cur.execute(
                f"SELECT DISTINCT {col} FROM users WHERE role='Employee' "
                f"AND {col} IS NOT NULL ORDER BY {col}"
            )
            vals = [r[0] for r in cur.fetchall()]
            print(f"  users.{col:18}: {vals[:14]}{' ...' if len(vals) > 14 else ''}")
        except pyodbc.Error as e:
            print(f"  users.{col:18}: ERR {e}")

    print("\n" + "=" * 65)
    print("PART 3: exercise filters via /api/hr/employees/search")
    print("=" * 65)
    for q in [
        "?status=active&per_page=5",
        "?status=active&department=PRODUCTION&per_page=5",
        "?status=active&department=NPD%20%26%20Design&per_page=5",
        "?status=active&category=WorkMen&per_page=5",
        "?status=active&division=Division%20A&per_page=5",
        "?search=BABY&per_page=5",
    ]:
        status, body = get(f"/api/hr/employees/search{q}", token)
        if status != 200:
            print(f"  [FAIL] {q}: {status} {body}"); continue
        emps = body.get("employees", [])
        sample = emps[0] if emps else None
        cols = list(sample.keys())[:6] if isinstance(sample, dict) else []
        print(f"  filter {q}: {len(emps)} match  sample-cols={cols}")

    print("\n" + "=" * 65)
    print("PART 4: Eview (master view) values for kept employees")
    print("=" * 65)
    cur.execute("SELECT DISTINCT vDepartment FROM Eview WHERE Live=1 ORDER BY vDepartment")
    print(f"  Eview.vDepartment: {[r[0] for r in cur.fetchall()]}")
    cur.execute("SELECT DISTINCT vCategory FROM Eview WHERE Live=1 ORDER BY vCategory")
    print(f"  Eview.vCategory:   {[r[0] for r in cur.fetchall()]}")
    cur.execute("SELECT DISTINCT vDivision FROM Eview WHERE Live=1 ORDER BY vDivision")
    print(f"  Eview.vDivision:   {[r[0] for r in cur.fetchall()]}")

    c.close()


if __name__ == "__main__":
    main()
