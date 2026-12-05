"""Hit every read-only API the UI uses and report status + row counts.
Run while the backend is up:  python demo_setup/smoke_test.py [base_url]
"""
import json
import sys
import urllib.request
from datetime import date, timedelta

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000"
T = date.today()
ym = T.strftime("%Y-%m")
prev = (T.replace(day=1) - timedelta(days=1))
fy = T.year if T.month >= 4 else T.year - 1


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
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"error": str(e)}


def size(d):
    if isinstance(d, dict):
        for k in ("data", "records", "employees", "attendance", "payroll", "rows", "leaves", "documents",
                  "allocations", "settlements", "appraisals", "history", "holidays", "shifts", "periods",
                  "departments", "designations", "divisions", "categories", "hostels", "logs", "entries",
                  "regularisations", "roster", "blood_groups", "levels", "grades", "sections", "job_roles",
                  "languages", "qualifications", "colleges", "universities", "relation_types", "branches",
                  "working_branches", "items", "report"):
            if k in d and isinstance(d[k], list):
                return f"{k}={len(d[k])}"
        return ",".join(list(d.keys())[:6])
    if isinstance(d, list):
        return f"list={len(d)}"
    return str(d)[:60]


def login(u, p):
    s, d = call("POST", "/api/login", body={"username": u, "password": p, "force_login": True})
    return d.get("token") if s == 200 else None


hr = login("hr_manager", "hr123")
print("HR login:", "OK" if hr else "FAILED")
emp_tok = None

checks = [
    "/api/hr/dashboard/stats", "/api/hr/employees", "/api/hr/employees/search?status=active",
    "/api/hr/employees/1010", "/api/hr/employees/next-id", "/api/hr/departments",
    "/api/hr/master/departments", "/api/hr/master/designations", "/api/hr/master/branches",
    "/api/hr/master/divisions",
    "/api/hr/lookup/blood-groups", "/api/hr/lookup/departments", "/api/hr/lookup/divisions",
    "/api/hr/lookup/designations", "/api/hr/lookup/sections", "/api/hr/lookup/grades", "/api/hr/lookup/levels",
    "/api/hr/lookup/categories", "/api/hr/lookup/job-roles", "/api/hr/lookup/relation-types",
    "/api/hr/lookup/qualifications", "/api/hr/lookup/qualification-branches", "/api/hr/lookup/colleges",
    "/api/hr/lookup/universities", "/api/hr/lookup/languages", "/api/hr/lookup/shifts",
    "/api/hr/lookup/working-branches", "/api/hr/lookup/hostels",
    "/api/hr/employees/1010/education", "/api/hr/employees/1010/family", "/api/hr/employees/1010/experience",
    "/api/hr/employees/1010/languages", "/api/hr/employees/1010/resign", "/api/hr/employees/1010/amenities",
    f"/api/hr/attendance?date_from={T}&date_to={T}",
    f"/api/hr/attendance?date_from={T.replace(day=1)}&date_to={T}",
    f"/api/hr/attendance/shift-summary?date={T}",
    "/api/hr/attendance/employee-history?employee_id=1010",
    f"/api/hr/reports/attendance?start_date={T.replace(day=1)}&end_date={T}",
    f"/api/hr/reports/leaves?start_date={T.replace(day=1) - timedelta(days=90)}&end_date={T}",
    "/api/hr/leaves", "/api/hr/leaves?status=Pending", "/api/hr/leaves/history", "/api/holidays",
    "/api/hr/payroll/salary-config", f"/api/hr/payroll?month={ym}", f"/api/hr/payroll?month={prev:%Y-%m}",
    f"/api/hr/payroll/payslip/1010?month={prev:%Y-%m}",
    f"/api/hr/meal-report?date={T}", "/api/admin/settings", "/api/hr/documents",
    "/api/shifts", "/api/shifts/lookup", "/api/employees/1010/shift", "/api/hr/shift-allocations",
    f"/api/hr/bonus?fy={fy - 1}", f"/api/hr/bonus?fy={fy}", "/api/hr/appraisals", "/api/hr/settlement",
    "/api/punch-records?limit=20", f"/api/punch-records?date_from={T.replace(day=1)}&date_to={T}&limit=50",
    "/api/punch-records/summary", "/api/punch-records/today",
    f"/api/hr/attendance-regularisation/roster?date={T}", "/api/hr/attendance-regularisation",
    f"/api/hr/ot-entry?date={T}", "/api/hr/ot-entry", "/api/canteen/history", "/api/meal-tokens/today",
    "/api/meal-tokens/history", f"/api/canteen/monthly-cost?month={ym}",
    "/api/salary-reports/available-periods",
]
for rt in ["management_salary", "naps_salary", "naps_ot", "staff_salary", "staff_ot", "trainee_salary",
           "trainee_ot", "workmen_salary", "workmen_ot", "salary", "ot_salary"]:
    checks.append(f"/api/salary-reports?report_type={rt}&year={prev.year}&month={prev.month}")
for rt in ["pf_ecr", "esi_contribution", "pf_abstract", "esi_abstract", "att_incentive"]:
    checks.append(f"/api/statutory-reports?report_type={rt}&year={prev.year}&month={prev.month}")

bad = 0
for p in checks:
    s, d = call("GET", p, hr)
    flag = "" if s == 200 else "   <-- " + str(d.get("error", d))[:150] if isinstance(d, dict) else ""
    if s != 200:
        bad += 1
    print(f"{s}  {p}  {size(d)}{flag}")

# settlement compute for a resigned employee
s, d = call("GET", "/api/hr/settlement", hr)

# employee self-service
s, d = call("GET", "/api/hr/employees", hr)
emps = d.get("employees", [])
print("\n-- employee self-service --")
s, d = call("POST", "/api/employee-login", body={"employee_id": "1010"})
emp_tok = d.get("token")
print(s, "employee-login 1010")
for p in ["/api/attendance/personal", "/api/attendance/today", "/api/attendance/summary", "/api/leaves",
          "/api/leaves/balance", "/api/leaves/history", "/api/employee/payslip?month=" + prev.strftime("%Y-%m"),
          "/api/employee/payslip-history", "/api/employee/category", "/api/employee/documents",
          "/api/punch-records?limit=10", "/api/punch-records/summary", "/api/punch-records/today",
          "/api/meal-tokens/today", "/api/meal-tokens/history", "/api/holidays"]:
    s, d = call("GET", p, emp_tok)
    if s != 200:
        bad += 1
    print(f"{s}  {p}  {size(d)}" + ("" if s == 200 else "   <-- " + str(d.get('error', d))[:150]))
print(f"\nnon-200 responses: {bad}")
