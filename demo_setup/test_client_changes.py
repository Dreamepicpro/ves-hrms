"""API checks for the 24-11-2026 client review changes. Backend must be running."""
import json
import sys
import urllib.request
from datetime import date, timedelta

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000"
ok = fail = 0


def call(method, path, token=None, body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        print("PASS", name, extra)
    else:
        fail += 1
        print("FAIL", name, extra)


s, d = call("POST", "/api/login", body={"username": "hr_manager", "password": "hr123", "force_login": True})
T = d["token"]

# 1. Mandatory fields
s, d = call("POST", "/api/hr/employees", T, {"employee_id": "9901", "full_name": "Test Only"})
check("create rejects missing mandatory", s == 400 and len(d.get("missing_fields", [])) == 10, str(d.get("missing_fields")))
s, nid = call("GET", "/api/hr/employees/next-id", T)
new_id = nid["next_employee_id"]
payload = {"employee_id": new_id, "full_name": "Demo Newjoiner", "gender": "F", "date_of_birth": "1998-05-14",
           "blood_group_id": "3", "employee_category": "2", "department_id": "12", "designation_id": "21",
           "resign_notice_days": "30", "perm_district": "Erode", "perm_pincode": "638001", "mobile": "9876543210",
           "aadhaar_number": "234567890123", "gross_salary": "18000", "shift": "2", "pf_applicable": True,
           "esi_applicable": True, "el_entitlement": "9",
           "deductions": [{"code": "FOOD", "enabled": True, "amount": 600}, {"code": "ROOM", "enabled": True, "amount": 750}]}
s, d = call("POST", "/api/hr/employees", T, dict(payload, aadhaar_number="1234"))
check("create rejects bad aadhaar", s == 400, d.get("error", ""))
s, d = call("POST", "/api/hr/employees", T, payload)
check("create with mandatory only (no email/login)", s == 201, json.dumps(d)[:160])
s, d = call("GET", f"/api/hr/employees/{new_id}", T)
e = d.get("employee", {})
check("new employee stored names + ids", e.get("department") == "Machining" and e.get("employee_category") == "WorkMen"
      and str(e.get("category_id")) == "2" and e.get("perm_district") == "Erode" and e.get("resign_notice_days") == 30
      and e.get("gender") == "F" and e.get("el_entitlement") == 9.0,
      f"{e.get('department')} {e.get('employee_category')} {e.get('category_id')} {e.get('perm_district')} "
      f"{e.get('resign_notice_days')} {e.get('gender')} {e.get('el_entitlement')}")
check("salary auto-calculated from gross", e.get("gross_salary") == 18000 and float(e.get("net_pay") or 0) > 0
      and float(e.get("ctc") or 0) > 18000, f"net={e.get('net_pay')} ctc={e.get('ctc')}")
check("new employee in payroll master (Eview)", e.get("ehr_department") == "Machining" and e.get("aadhaar_number") == "234567890123",
      f"ehr_department={e.get('ehr_department')} aadhaar={e.get('aadhaar_number')}")
s, d = call("GET", f"/api/hr/employees/{new_id}/deductions", T)
check("deductions saved", d.get("values", {}).get("FOOD", {}).get("amount") == 600, str(d.get("values")))

# update
upd = dict(payload)
upd.update(perm_district="Salem", resign_notice_days="45", department_id="13", el_entitlement="12")
s, d = call("PUT", f"/api/hr/employees/{new_id}", T, upd)
check("update ok", s == 200, json.dumps(d)[:120])
s, d = call("GET", f"/api/hr/employees/{new_id}", T)
e = d["employee"]
check("update persisted", e.get("department") == "Assembly" and e.get("perm_district") == "Salem"
      and e.get("resign_notice_days") == 45 and e.get("ehr_department") == "Assembly",
      f"{e.get('department')} {e.get('perm_district')} {e.get('resign_notice_days')} {e.get('ehr_department')}")
s, d = call("PUT", f"/api/hr/employees/{new_id}", T, dict(upd, perm_district=""))
check("update rejects blank mandatory", s == 400, d.get("error", ""))

# 2. EL entitlement
s, d = call("GET", "/api/hr/el-entitlements", T)
row = next((r for r in d["employees"] if r["employee_id"] == new_id), {})
check("EL entitlement listed (no default 12)", row.get("el_entitlement") == 12.0 and row.get("el_total") == 12.0, str(row))
s, d = call("PUT", "/api/hr/el-entitlements", T, {"items": [{"employee_id": new_id, "el_entitlement": 7.5}]})
s, d = call("GET", "/api/hr/el-entitlements", T)
row = next((r for r in d["employees"] if r["employee_id"] == new_id), {})
check("EL entitlement bulk save", row.get("el_available") == 7.5, str(row))

# deductions summary
s, d = call("GET", "/api/hr/deductions/summary", T)
check("deductions summary", s == 200 and d["count"] > 100 and d["totals"]["total"] > 0, f"count={d.get('count')}")
s, d = call("POST", "/api/hr/deduction-types", T, {"name": "Labour Welfare Fund"})
check("add deduction type", s == 201, str(d))

# 3. meal entry
s, d = call("POST", "/api/hr/meal-entries", T, {"employee_id": new_id, "meal_type": "Snacks", "quantity": 2, "remarks": "test"})
check("add meal entry", s == 201, str(d))
s, d = call("GET", f"/api/hr/meal-entries/daily?date={date.today()}", T)
mine = next((r for r in d["employees"] if r["employee_id"] == new_id), {})
check("daily meal report", mine.get("snacks") == 2 and mine.get("amount") == 30, str(mine))
mid = next(x["id"] for x in d["entries"] if x["employee_id"] == new_id)
s, d = call("DELETE", f"/api/hr/meal-entries/{mid}", T)
check("delete manual meal entry", s == 200)

# 4. exits
s, d = call("GET", "/api/hr/exits", T)
check("exit report lists seeded exits", s == 200 and d["summary"]["total"] >= 8, str(d.get("summary", {}).get("total")))
lwd = (date.today() - timedelta(days=1)).isoformat()
s, d = call("POST", "/api/hr/exits", T, {"employee_id": new_id, "exit_type": "Resignation", "exit_reason": "Higher Studies",
                                         "reason_details": "test", "resignation_date": (date.today() - timedelta(days=20)).isoformat(),
                                         "last_working_date": lwd, "deactivate": True})
check("record exit", s == 200 and d.get("deactivated"), str(d))
xid = d.get("id")
s, d = call("POST", "/api/hr/exits", T, {"employee_id": new_id, "exit_type": "Resignation"})
check("exit requires reason", s == 400)

# cleanup test employee
call("DELETE", f"/api/hr/exits/{xid}", T)
s, d = call("DELETE", f"/api/hr/employees/{new_id}", T)
print(f"\n{ok} passed, {fail} failed (test employee {new_id} delete status {s})")
