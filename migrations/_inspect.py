"""Read snapshot files and print summaries for the migration scripts."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def cols(table_dict):
    rows = sorted(table_dict, key=lambda c: c["pos"])
    for c in rows:
        ml = f"({c['max_len']})" if c["max_len"] not in (None, -1) else ""
        print(f"  {c['column']:30} {c['type']}{ml:10} nullable={c['nullable']} default={c['default']}")


def show(db, key_tables):
    path = os.path.join(HERE, f"_schema_{db.lower()}.json")
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    rc = d["row_counts"]
    print(f"\n========= {db} =========")
    print(f"Total tables: {len(d['tables'])}, total FKs: {len(d['foreign_keys'])}")
    print("\n-- rowcounts --")
    for t in key_tables:
        print(f"  {t}: {rc.get(t, 'NOT FOUND')}")
    for t in key_tables:
        if t in d["tables"]:
            print(f"\n-- {t} --")
            cols(d["tables"][t])


VES_TABLES = [
    "users", "attendance", "leave_applications", "leave_balances", "leave_history",
    "meal_tokens", "payroll", "holidays", "attendance_regularisation", "ot_entries",
    "audit_logs", "blacklisted_tokens", "system_settings", "blood_groups",
    "departments", "designations", "divisions", "branches", "grades", "levels",
    "sections", "job_roles", "skills", "cost_centers", "hostels", "documents",
    "custom_requests",
]
EHR_TABLES = [
    "Employee", "Eview", "EmployeeCompany", "EAddress", "EProofNos", "EContact",
    "ESalary", "EStudies", "ERelation", "EExperience", "EmpLanguages", "EmpAmenities",
    "Department", "Designation", "Shift", "Branch", "Division", "Grade", "Levels",
    "Category", "JobRole", "Section",
]

show("ves_hrms", VES_TABLES)
show("eHR", EHR_TABLES)
