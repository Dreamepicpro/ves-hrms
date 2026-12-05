"""Module D smoke test — Full & Final Settlement.

Strategy: compute → save → edit → approve → pay → cleanup using emp 1001
(a real employee with hire_date, real ESalary data, attendance rows).
We never actually delete the employee — only the F&F record we create.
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
RES_DATE = "2026-04-15"   # resignation date
LWD_DATE = "2026-04-30"   # last working date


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
                               "employee_id": u[1], "session_id": f"smoke-ff-{role}"},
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
    print(f"Module D smoke — F&F Settlement (employee {TEST_EMP})")
    print("=" * 70)

    # Pre-clean: remove any previous test rows + reset Employee.nFFEli
    c = db(); cur = c.cursor()
    cur.execute("DELETE FROM final_settlements WHERE employee_id=?", TEST_EMP)
    cur.execute("UPDATE Employee SET nFFEli = 0 WHERE vEmpNo=?", (TEST_EMP,))
    c.commit(); c.close()

    admin_tok = mint('Admin')
    results = []

    # 1. Compute (preview)
    step(1, f"GET /api/hr/settlement/{TEST_EMP}/compute (preview)")
    code, body = call("GET", f"/api/hr/settlement/{TEST_EMP}/compute?resignation_date={RES_DATE}&last_working_date={LWD_DATE}", admin_tok)
    ok = (code == 200 and isinstance(body, dict)
          and 'pending_salary' in body and 'pending_bonus' in body
          and 'el_encashment' in body and 'net_payable' in body)
    if ok:
        ps = body['pending_salary']
        pb = body['pending_bonus']
        el = body['el_encashment']
        print(f"  monthly_gross={ps['monthly_gross']}, days_worked={ps['days_worked']}, pending_salary={ps['amount']}")
        print(f"  bonus breakdown items={len(pb['breakdown'])}, total={pb['total']}")
        print(f"  EL: unused={el['unused_days']}, amount={el['amount']}")
        print(f"  net_payable={body['net_payable']}")
        # Sanity: pending_salary == round((gross/26)*days, 2)
        expected_ps = round((float(ps['monthly_gross']) / 26.0) * float(ps['days_worked']), 2)
        formula_ok = abs(float(ps['amount']) - expected_ps) < 0.01
        # Sanity: net = salary + bonus + el - debits + refund
        ded = body['deductions']
        expected_net = round(
            float(ps['amount']) + float(pb['total']) + float(el['amount'])
            - float(ded['id_card_debit']) - float(ded['uniform_debit'])
            - float(ded['other_debit']) + float(ded['refund_amount']),
            2,
        )
        net_ok = abs(float(body['net_payable']) - expected_net) < 0.01
        print(f"  formula checks: pending_salary={'OK' if formula_ok else 'FAIL'}, net_payable={'OK' if net_ok else 'FAIL'}")
        ok = ok and formula_ok and net_ok
    print(f"  [{'OK' if ok else 'FAIL'}] HTTP {code}")
    results.append(("compute preview", ok))

    # 2. Save the computed values
    step(2, "POST /api/hr/settlement (save Draft)")
    payload = {
        "employee_id": TEST_EMP,
        "resignation_date": RES_DATE,
        "last_working_date": LWD_DATE,
        "monthly_gross": body['pending_salary']['monthly_gross'],
        "days_worked": body['pending_salary']['days_worked'],
        "pending_salary": body['pending_salary']['amount'],
        "bonus_breakdown": body['pending_bonus']['breakdown'],
        "pending_bonus_total": body['pending_bonus']['total'],
        "unused_el_days": body['el_encashment']['unused_days'],
        "el_encashment": body['el_encashment']['amount'],
        "id_card_debit": body['deductions']['id_card_debit'],
        "uniform_debit": body['deductions']['uniform_debit'],
        "other_debit": body['deductions']['other_debit'],
        "refund_amount": body['deductions']['refund_amount'],
        "notes": "smoke-test F&F",
    }
    code, sbody = call("POST", "/api/hr/settlement", admin_tok, payload)
    ok = (code == 201 and isinstance(sbody, dict) and sbody.get('id'))
    settlement_id = sbody.get('id') if isinstance(sbody, dict) else None
    print(f"  HTTP {code}, id={settlement_id}, net_payable={sbody.get('net_payable')}")
    results.append(("save Draft", ok))

    # 3. List by employee
    step(3, f"GET /api/hr/settlement?employee_id={TEST_EMP}")
    code, lbody = call("GET", f"/api/hr/settlement?employee_id={TEST_EMP}", admin_tok)
    ok = (code == 200 and isinstance(lbody, dict) and lbody.get('count', 0) >= 1)
    print(f"  HTTP {code}, count={lbody.get('count') if isinstance(lbody, dict) else '?'}")
    results.append(("list by employee", ok))

    # 4. GET single (bonus breakdown JSON expanded)
    step(4, f"GET /api/hr/settlement/{settlement_id}")
    code, dbody = call("GET", f"/api/hr/settlement/{settlement_id}", admin_tok)
    ok = (code == 200 and isinstance(dbody, dict) and isinstance(dbody.get('bonus_breakdown'), list))
    print(f"  HTTP {code}, breakdown items={len(dbody.get('bonus_breakdown', []))}")
    results.append(("get single", ok))

    # 5. PUT — edit deductions; net should recompute
    step(5, "PUT — add id_card_debit=500, other_debit=200 -> net drops by 700")
    pre_net = float(sbody.get('net_payable'))
    code, ubody = call("PUT", f"/api/hr/settlement/{settlement_id}", admin_tok, {
        "id_card_debit": 500, "other_debit": 200, "notes": "smoke-test updated",
    })
    ok_call = (code == 200)
    post_net = float(ubody.get('net_payable')) if isinstance(ubody, dict) else 0
    expected = round(pre_net - 500 - 200 + 0, 2)
    ok_calc = abs(post_net - expected) < 0.01
    print(f"  HTTP {code}, net before={pre_net}, after={post_net} (expected ~{expected})")
    results.append(("edit deductions + recompute net", ok_call and ok_calc))

    # 6. Approve
    step(6, "POST /approve")
    code, abody = call("POST", f"/api/hr/settlement/{settlement_id}/approve", admin_tok)
    ok = (code == 200)
    print(f"  HTTP {code}, body={abody}")
    results.append(("approve", ok))

    # 7. PUT after Approve — should be rejected (409)
    step(7, "PUT after Approve (expect 409)")
    code, body = call("PUT", f"/api/hr/settlement/{settlement_id}", admin_tok, {"other_debit": 999})
    ok = (code == 409)
    print(f"  HTTP {code}, body={body}")
    results.append(("edit-after-approve rejected", ok))

    # 8. Pay
    step(8, "POST /pay (terminal) + check Employee.nFFEli")
    code, pbody = call("POST", f"/api/hr/settlement/{settlement_id}/pay", admin_tok)
    ok_call = (code == 200)
    # Verify Employee.nFFEli=1 was set
    c = db(); cur = c.cursor()
    cur.execute("SELECT nFFEli FROM Employee WHERE vEmpNo=?", TEST_EMP)
    fe = cur.fetchone()[0]; c.close()
    ok_eli = (fe == 1)
    print(f"  HTTP {code}, body={pbody}, Employee.nFFEli={fe} (expected 1)")
    results.append(("pay + nFFEli=1", ok_call and ok_eli))

    # 9. Pay again — should fail (already Paid, not Approved)
    step(9, "Pay again after Paid (expect 409)")
    code, body = call("POST", f"/api/hr/settlement/{settlement_id}/pay", admin_tok)
    ok = (code == 409)
    print(f"  HTTP {code}, body={body}")
    results.append(("re-pay rejected", ok))

    # 10. Cleanup
    step(10, "Cleanup")
    c = db(); cur = c.cursor()
    cur.execute("DELETE FROM final_settlements WHERE employee_id=?", TEST_EMP)
    cur.execute("UPDATE Employee SET nFFEli=0 WHERE vEmpNo=?", (TEST_EMP,))
    c.commit()
    cur.execute("SELECT COUNT(*) FROM final_settlements WHERE employee_id=?", TEST_EMP)
    remaining = cur.fetchone()[0]
    c.close()
    ok = (remaining == 0)
    print(f"  remaining rows: {remaining} (expected 0)")
    results.append(("cleanup", ok))

    print("\n" + "=" * 70)
    print("SUMMARY")
    p = sum(1 for _, ok in results if ok); f = len(results) - p
    for label, ok in results:
        print(f"  [{'OK' if ok else 'FAIL'}] {label}")
    print(f"\nOverall: {p} pass, {f} fail")


if __name__ == "__main__":
    main()
