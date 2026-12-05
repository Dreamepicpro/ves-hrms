"""Module C smoke test — Appraisal Module.

Asserts:
  - POST creates appraisal; after_salary auto-computed when omitted.
  - GET ?employee_id=X lists for that employee.
  - PUT edits while Draft; rejected after Finalize.
  - Finalize -> Reopen (Admin) flow.
  - Rating label populated server-side from rating int.
  - Cleanup (DELETE) removes the test row.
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
TEST_EMP = "1001"


def db():
    return pyodbc.connect(CONN)


def mint(role):
    c = db(); cur = c.cursor()
    cur.execute("SELECT TOP 1 username, employee_id, full_name, role, email FROM users WHERE role=? AND is_active=1", role)
    u = cur.fetchone(); c.close()
    app = Flask(__name__); app.config["JWT_SECRET_KEY"] = JWT_SECRET
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=3); JWTManager(app)
    with app.app_context():
        return create_access_token(
            identity=u[0],
            additional_claims={"role": u[3], "name": u[2], "email": u[4],
                               "employee_id": u[1], "session_id": f"smoke-appraisal-{role}"},
        )


def call(method, path, token, body=None):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}{path}", headers=headers, method=method, data=data)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read().decode("utf-8", "replace")
            try: return r.status, json.loads(text)
            except Exception: return r.status, text
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try: return e.code, json.loads(text)
        except Exception: return e.code, text


def step(n, label):
    print(f"\n----- step {n}: {label} -----")


def main():
    print("=" * 70)
    print(f"Module C smoke — Appraisal Module (test employee {TEST_EMP})")
    print("=" * 70)
    admin_tok = mint('Admin')
    results = []

    # Pre-clean: remove any test appraisals for this employee from previous runs
    c = db(); cur = c.cursor()
    cur.execute("DELETE FROM appraisal_records WHERE employee_id=? AND comments LIKE 'smoke%'", TEST_EMP)
    c.commit(); c.close()

    today = datetime.now().date().isoformat()

    # 1. Create appraisal WITHOUT after_salary (server should auto-compute)
    step(1, "POST /api/hr/appraisals (no after_salary -> server auto-computes)")
    code, body = call("POST", "/api/hr/appraisals", admin_tok, {
        "employee_id": TEST_EMP,
        "review_date": today,
        "reviewer_name": "Smoke Test Reviewer",
        "rating": 4,
        "appraisal_pct": 0.10,             # 10% raise
        "before_salary": 50000,
        "comments": "smoke-A",
    })
    ok = (code == 201 and isinstance(body, dict) and body.get('id')
          and abs(body.get('after_salary', 0) - 55000) < 1
          and body.get('rating_label') == 'Exceeds Expectations')
    print(f"  HTTP {code}, id={body.get('id')}, after_salary={body.get('after_salary')}, rating_label={body.get('rating_label')}")
    new_id = body.get('id') if isinstance(body, dict) else None
    results.append(("create + auto after_salary", ok))

    # 2. GET ?employee_id=X
    step(2, f"GET /api/hr/appraisals?employee_id={TEST_EMP}")
    code, body = call("GET", f"/api/hr/appraisals?employee_id={TEST_EMP}", admin_tok)
    ok = (code == 200 and isinstance(body, dict) and body.get('count', 0) >= 1
          and 'rating_labels' in body)
    if ok:
        match = next((a for a in body['appraisals'] if a['id'] == new_id), None)
        ok = match is not None and match['rating'] == 4
    print(f"  HTTP {code}, count={body.get('count') if isinstance(body, dict) else '?'}")
    results.append(("GET by employee_id", ok))

    # 3. PUT edit while Draft (change rating + comments + with explicit after_salary)
    step(3, "PUT edit while Draft")
    code, body = call("PUT", f"/api/hr/appraisals/{new_id}", admin_tok, {
        "rating": 5, "comments": "smoke-A-edited",
        "after_salary": 60000,
    })
    ok = (code == 200)
    print(f"  HTTP {code}, body={body}")
    results.append(("edit while Draft", ok))

    # 4. Verify edit in DB
    c = db(); cur = c.cursor()
    cur.execute("SELECT rating, rating_label, comments, after_salary FROM appraisal_records WHERE id=?", new_id)
    row = cur.fetchone(); c.close()
    if row:
        ok = (row[0] == 5 and row[1] == 'Outstanding' and row[2] == 'smoke-A-edited' and float(row[3]) == 60000.0)
        print(f"  DB row: rating={row[0]}, label={row[1]}, comments={row[2]}, after_salary={row[3]}")
    else:
        ok = False
    results.append(("edit persisted", ok))

    # 5. Finalize
    step(5, "POST /finalize")
    code, body = call("POST", f"/api/hr/appraisals/{new_id}/finalize", admin_tok)
    ok = (code == 200)
    print(f"  HTTP {code}, body={body}")
    results.append(("finalize", ok))

    # 6. PUT after Finalize — should be rejected (409)
    step(6, "PUT after Finalize (expect 409)")
    code, body = call("PUT", f"/api/hr/appraisals/{new_id}", admin_tok, {"rating": 3})
    ok = (code == 409)
    print(f"  HTTP {code}, body={body}")
    results.append(("edit-after-final rejected", ok))

    # 7. Admin reopen
    step(7, "POST /reopen (Admin)")
    code, body = call("POST", f"/api/hr/appraisals/{new_id}/reopen", admin_tok)
    ok = (code == 200)
    print(f"  HTTP {code}, body={body}")
    results.append(("reopen", ok))

    # 8. Validation: bad rating
    step(8, "POST invalid rating=9 (expect 400)")
    code, body = call("POST", "/api/hr/appraisals", admin_tok, {
        "employee_id": TEST_EMP, "review_date": today,
        "reviewer_name": "x", "rating": 9, "appraisal_pct": 0.1, "before_salary": 1000,
    })
    ok = (code == 400)
    print(f"  HTTP {code}, body={body}")
    results.append(("validate rating", ok))

    # 9. DELETE cleanup
    step(9, f"DELETE /api/hr/appraisals/{new_id}")
    code, body = call("DELETE", f"/api/hr/appraisals/{new_id}", admin_tok)
    ok = (code == 200)
    print(f"  HTTP {code}, body={body}")
    results.append(("delete cleanup", ok))

    # 10. Final assertion: row gone
    c = db(); cur = c.cursor()
    cur.execute("SELECT COUNT(*) FROM appraisal_records WHERE id=?", new_id)
    remaining = cur.fetchone()[0]; c.close()
    ok = (remaining == 0)
    print(f"  Final remaining rows for id {new_id}: {remaining} (expected 0)")
    results.append(("final-state clean", ok))

    print("\n" + "=" * 70)
    print("SUMMARY")
    p = sum(1 for _, ok in results if ok); f = len(results) - p
    for label, ok in results:
        print(f"  [{'OK' if ok else 'FAIL'}] {label}")
    print(f"\nOverall: {p} pass, {f} fail")


if __name__ == "__main__":
    main()
