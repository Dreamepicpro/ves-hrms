"""API checks for the 12-12-2026 client feedback. Backend must be running.
Usage: venv\\Scripts\\python.exe demo_setup\\test_feedback_dec12.py [http://127.0.0.1:5000]"""
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"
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
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print("PASS" if cond else "FAIL", name, extra if not cond else "")


s, d = call("POST", "/api/login", body={"username": "hr_manager", "password": "hr123", "force_login": True})
T = d["token"]

# 1. Department & Designation list + Others
deps = call("GET", "/api/hr/master/departments", T)[1]["departments"]
names = [x["department_name"] for x in deps]
check("client department list + Others last",
      names[:-1] == sorted(["Accounts", "Admin", "HO", "HRD", "Maintenance", "NPD & Design", "Production",
                            "Production Planning Control", "Purchase", "QAD", "Sales", "Stores & Dispatch"])
      and names[-1] == "Others", str(names))
des = call("GET", "/api/hr/master/designations", T)[1]["designations"]
dept_id = {x["department_name"]: x["id"] for x in deps}
by_dept = lambda n: sorted(x["designation_name"] for x in des if x["department_id"] == dept_id[n])
check("designations mapped to department (QAD)", by_dept("QAD") == sorted(
    ["QAD Manager", "Senior Quality Engineer", "Junior Quality Inspector", "Quality Supervisor",
     "Quality Technician", "Helper"]), str(by_dept("QAD")))
check("designation Others last", des[-1]["designation_name"] == "Others", des[-1]["designation_name"])

new_id = call("GET", "/api/hr/employees/next-id", T)[1]["next_employee_id"]
desig_others = des[-1]["id"]
base = {"employee_id": new_id, "full_name": "Feedback Tester", "gender": "M", "date_of_birth": "1995-02-11",
        "blood_group_id": "2", "employee_category": "1", "department_id": str(dept_id["Others"]),
        "department_other": "Tool Room", "designation_id": str(desig_others), "designation_other": "Tool Room Fitter",
        "resign_notice_days": "30", "perm_district": "Coimbatore", "perm_pincode": "641014",
        "mobile": "9876501234", "aadhaar_number": "345678901234", "gross_salary": "72890",
        "pf_applicable": True, "esi_applicable": False}

# 2. UAN 12 digits
for bad in ("12345", "1234567890123", "12345678901A"):
    s, d = call("POST", "/api/hr/employees", T, dict(base, uan_number=bad))
    check(f"UAN '{bad}' rejected", s == 400 and "UAN" in d.get("error", ""), str((s, d.get("error"))))
s, d = call("POST", "/api/hr/employees", T, dict(base, uan_number="101234567890"))
check("create with 12-digit UAN + Others dept/designation", s == 201, json.dumps(d)[:200])
e = call("GET", f"/api/hr/employees/{new_id}", T)[1].get("employee", {})
check("Others -> typed department saved", e.get("department") == "Tool Room" and e.get("ehr_department") == "Tool Room",
      f"{e.get('department')} / {e.get('ehr_department')}")
check("Others -> typed designation saved", e.get("position") == "Tool Room Fitter", str(e.get("position")))
check("UAN stored", e.get("uan_number") == "101234567890", str(e.get("uan_number")))
names2 = [x["department_name"] for x in call("GET", "/api/hr/master/departments", T)[1]["departments"]]
check("typed department now in dropdown", "Tool Room" in names2)
s, d = call("PUT", f"/api/hr/employees/{new_id}", T, dict(base, uan_number="98765"))
check("update rejects 5-digit UAN", s == 400 and "UAN" in d.get("error", ""), str(d))

# 3. PF calculation (client's PF Calculation Model.xlsx)
check("gross 72890: PF capped at 25000 -> 3000",
      float(e.get("pf_contribution") or 0) == 3000, str(e.get("pf_contribution")))
from app import compute_salary_from_gross as c  # noqa: E402
r = c(72890)
check("salary split 50/25/15/10", (r["basic_da"], r["hra"], r["oa"], r["wa"]) == (36445, 18223, 10934, 7289), str(r))
check("PF salary = BA&DA capped 25000, EPF 12%", r["pf_salary"] == 25000 and r["pf_deduction"] == 3000, str(r))
r = c(20000)
check("gross 20000: PF on BA&DA 10000 -> 1200; ESI on 18000 -> 135",
      r["pf_deduction"] == 1200 and r["esi_salary"] == 18000 and r["esi_deduction"] == 135, str(r))
# The two sample rows of the client's sheet (earned month)
from app import excel_round as _xr  # noqa: E402
for fixed, pdays, exp in ((72890, 24, (67283, 33642, 16821, 10092, 25000, 60555, 3000)),
                          (62190, 24, (57406, 28703, 14352, 8611, 25000, 51666, 3000))):
    earned = _xr(fixed / 26 * pdays)
    ba, hra, oa = _xr(earned * .5), _xr(earned * .25), _xr(earned * .15)
    got = (earned, ba, hra, oa, min(ba, 25000), ba + hra + oa, _xr(min(ba, 25000) * .12))
    check(f"sheet row fixed {fixed}: earned/BA/HRA/OA/PF sal/ESI sal/EPF match", got == exp, f"{got} vs {exp}")

# monthly payroll (ESalary) follows the model for every employee this month
s, d = call("GET", "/api/hr/payroll", T)
rows = d.get("payroll", [])
check("payroll list loads", s == 200 and len(rows) > 50, f"{s} {len(rows)}")
from engine.Db_connection import get_ehr_db_connection  # noqa: E402
from app import excel_round as xr  # noqa: E402
cur = get_ehr_db_connection().cursor()
cur.execute("""SELECT TOP 400 nEmp_id, nFixedSal, nEarned, nPFGrossPay, nPF, nESIGrossPay, nESI, nPFELi, nESIEli
               FROM ESalary ORDER BY nYear DESC, nMonth_id DESC""")
bad = []
for r in cur.fetchall():
    earned = float(r["nEarned"])
    ba, hra, oa = xr(earned * .5), xr(earned * .25), xr(earned * .15)
    exp_pf = xr(min(ba, 25000) * .12) if r["nPFELi"] == 2 else 0
    exp_esi_w = (ba + hra + oa) if (r["nESIEli"] == 2 and float(r["nFixedSal"]) <= 21000) else 0
    exp_esi = xr(exp_esi_w * .0075) if r["nESIEli"] == 2 else 0
    if (float(r["nPFGrossPay"]), float(r["nPF"]), float(r["nESIGrossPay"]), float(r["nESI"])) != (ba, exp_pf, exp_esi_w, exp_esi):
        bad.append((r["nEmp_id"], earned, r["nPF"], exp_pf, r["nESI"], exp_esi))
check("400 salary rows: PF salary = earned BA&DA, EPF 12% capped 25000, ESI 0.75%", not bad, str(bad[:5]))

# 4. College / University typed
edu = [{"qualification_id": "1", "college_name": "PSG College of Technology, Peelamedu",
        "university_name": "Anna University, Chennai", "year_of_completion": "2016", "percentage": "78.5"}]
s, d = call("POST", f"/api/hr/employees/{new_id}/education", T, {"education": edu})
check("education with typed college/university saved", s == 200, str(d))
got = call("GET", f"/api/hr/employees/{new_id}/education", T)[1]["education"]
check("typed names returned", got and got[0]["college_name"] == "PSG College of Technology, Peelamedu"
      and got[0]["university_name"] == "Anna University, Chennai", str(got))

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
