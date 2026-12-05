"""
HR Dashboard end-to-end smoke test.

Mints a JWT for an existing Admin user (using the same flask-jwt-extended
config as app.py), then issues GET against every endpoint each HR-dashboard
tab calls. Reports per-tab pass/fail with row counts where applicable.

Run with the backend (python app.py) already up on http://localhost:5000.
"""
import json
import os
import sys
import time
import urllib.request
import urllib.error
from datetime import timedelta

import pyodbc
from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token

BASE = f"http://localhost:{os.environ.get('FLASK_PORT', '5000')}"
CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)
JWT_SECRET = "jwt-secret-change-in-prod"


def get_admin_username():
    c = pyodbc.connect(CONN)
    cur = c.cursor()
    cur.execute(
        "SELECT TOP 1 username, employee_id, full_name, role, email "
        "FROM users WHERE role='Admin' AND is_active=1 ORDER BY id"
    )
    row = cur.fetchone()
    c.close()
    if not row:
        sys.exit("No active Admin user found.")
    return {
        "username": row[0],
        "employee_id": row[1],
        "full_name": row[2],
        "role": row[3],
        "email": row[4],
    }


def mint_token(user):
    """Build the same JWT structure that POST /api/login produces."""
    app = Flask(__name__)
    app.config["JWT_SECRET_KEY"] = JWT_SECRET
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=3)
    JWTManager(app)
    with app.app_context():
        return create_access_token(
            identity=user["username"],
            additional_claims={
                "role": user["role"],
                "name": user["full_name"],
                "email": user["email"],
                "employee_id": user["employee_id"],
                "session_id": "smoke-test-session",
            },
        )


def hit(path, token, method="GET", body=None):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}{path}", headers=headers, method=method, data=data)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body_text = r.read().decode("utf-8", "replace")
            return r.status, time.time() - t0, body_text
    except urllib.error.HTTPError as e:
        return e.code, time.time() - t0, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, time.time() - t0, str(e)


def summarize(body_text, max_chars=200):
    try:
        data = json.loads(body_text)
        if isinstance(data, dict):
            for key in ("departments", "designations", "divisions", "branches",
                         "blood_groups", "shifts", "categories", "sections", "grades",
                         "levels", "job_roles", "qualifications", "qualification_branches",
                         "colleges", "universities", "languages", "working_branches",
                         "hostels", "relation_types", "marital_status", "employees",
                         "leaves", "leave_history", "history", "documents", "regularisations",
                         "ot_entries", "records", "data", "items", "available_periods",
                         "stats", "results", "settings", "punch_records", "summary"):
                v = data.get(key)
                if isinstance(v, list):
                    return f"{key}={len(v)}"
                if isinstance(v, dict):
                    return f"{key}=dict({len(v)} keys)"
            keys = list(data.keys())
            return f"keys={keys[:6]}"
        elif isinstance(data, list):
            return f"list({len(data)})"
    except Exception:
        pass
    return body_text[:max_chars].replace("\n", " ")


# --------------------------------------------------------------------------
# Endpoints to sweep, grouped by HR-dashboard tab.
# Only safe GET endpoints are included (no POST/PUT/DELETE which would mutate).
# --------------------------------------------------------------------------
TABS = {
    "Overview": [
        "/api/hr/dashboard/stats",
        "/api/hr/employees/search?status=active&page=1&per_page=10",
        "/api/hr/master/departments",
        "/api/hr/master/designations",
        "/api/hr/master/divisions",
        "/api/hr/lookup/blood-groups",
    ],
    "Employee Master": [
        "/api/hr/employees/search?status=all&per_page=10",
        "/api/hr/employees/next-id",
        "/api/hr/master/branches",
        "/api/hr/lookup/sections",
        "/api/hr/lookup/grades",
        "/api/hr/lookup/levels",
        "/api/hr/lookup/categories",
        "/api/hr/lookup/job-roles",
        "/api/hr/lookup/relation-types",
        "/api/hr/lookup/marital-status",
        "/api/hr/lookup/qualifications",
        "/api/hr/lookup/qualification-branches",
        "/api/hr/lookup/colleges",
        "/api/hr/lookup/universities",
        "/api/hr/lookup/languages",
        "/api/hr/lookup/shifts",
        "/api/hr/lookup/working-branches",
        "/api/hr/lookup/hostels",
    ],
    "Company Attendance": [
        "/api/hr/attendance",
        "/api/punch-records",
        "/api/punch-records/summary",
    ],
    "Reports": [
        "/api/hr/reports/attendance",
        "/api/hr/reports/leaves",
    ],
    "Payroll Management": [
        "/api/hr/payroll?month=2025-12",
        "/api/hr/payroll/salary-config",
    ],
    "Document Review": [
        "/api/hr/documents",
    ],
    "Leave Approvals": [
        "/api/hr/leaves?status=Pending",
        "/api/hr/leaves?status=Approved",
        "/api/hr/leaves/history",
    ],
    "Meal Reports": [
        "/api/canteen/history",
    ],
    "Manage Designations": [
        "/api/hr/master/designations",
    ],
    "Shift Allocation": [
        "/api/shifts/lookup",
        "/api/hr/lookup/categories",
    ],
    "Attendance Regularisation": [
        "/api/hr/attendance-regularisation",
        "/api/hr/departments",
        "/api/hr/ot-entry",
    ],
    "Salary Reports": [
        "/api/salary-reports/available-periods",
    ],
    "Settings": [
        "/api/admin/settings",
    ],
}


def main():
    user = get_admin_username()
    print(f"Test admin: {user['username']!r} (role={user['role']!r}, emp={user['employee_id']!r})")
    token = mint_token(user)
    print(f"Token minted (len={len(token)})\n")

    pass_count = fail_count = 0
    summary_per_tab = {}

    for tab_name, paths in TABS.items():
        print(f"=== {tab_name} ({len(paths)} endpoints) ===")
        tab_pass = tab_fail = 0
        for path in paths:
            status, dt, body = hit(path, token)
            line = f"  [{status}] {dt*1000:6.0f}ms  {path:55}"
            if status == 200:
                line += f"  ->  {summarize(body)}"
                tab_pass += 1
                pass_count += 1
            else:
                short = summarize(body, max_chars=160)
                line += f"  FAIL  {short}"
                tab_fail += 1
                fail_count += 1
            print(line)
        summary_per_tab[tab_name] = (tab_pass, tab_fail)
        print()

    print("=" * 60)
    print("SUMMARY")
    for tab_name, (p, f) in summary_per_tab.items():
        flag = "OK  " if f == 0 else "FAIL"
        print(f"  [{flag}] {tab_name:30} {p}/{p+f} pass")
    print(f"\nOverall: {pass_count} pass, {fail_count} fail")


if __name__ == "__main__":
    main()
