"""List all ves_hrms tables and check eHR for naming collisions."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(HERE, "_schema_ves_hrms.json"), encoding="utf-8") as f:
    ves = json.load(f)
with open(os.path.join(HERE, "_schema_ehr.json"), encoding="utf-8") as f:
    ehr = json.load(f)

print("=== All ves_hrms tables (rowcounts) ===")
for t in sorted(ves["tables"].keys()):
    rc = ves["row_counts"].get(t, "?")
    print(f"  {t:35} rows={rc}")

print("\n=== Naming collisions (case-insensitive) between ves_hrms and eHR ===")
ehr_lower = {t.lower(): t for t in ehr["tables"]}
for t in sorted(ves["tables"].keys()):
    if t.lower() in ehr_lower:
        print(f"  ves_hrms.{t}  <->  eHR.{ehr_lower[t.lower()]}")
