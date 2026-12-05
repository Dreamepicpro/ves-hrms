"""Analyze the nOTAft values to understand units used"""
from engine.Db_connection import get_ehr_db_connection

print("=== Analyzing eHR Shift OT Thresholds ===")
conn = get_ehr_db_connection()
cursor = conn.cursor()
cursor.execute("SELECT nShift_id, vShift, nhrs, nOTAft FROM Shift WHERE Live = 1")
rows = cursor.fetchall()

print(f"\nShift Analysis:")
print("-" * 80)
print(f"{'ID':<5} {'Name':<20} {'Hours':<8} {'nOTAft':<10} {'As Hours':<12} {'As Mins->Hrs':<12}")
print("-" * 80)

for r in rows:
    ot_raw = r['nOTAft'] or 0
    hrs = r['nhrs'] or 0
    # Try different interpretations
    as_hours = float(ot_raw)
    as_mins_to_hrs = round(float(ot_raw) / 60, 2) if ot_raw else 0
    
    print(f"{r['nShift_id']:<5} {r['vShift']:<20} {hrs:<8.1f} {ot_raw:<10} {as_hours:<12.1f} {as_mins_to_hrs:<12.2f}")

conn.close()

print("\n" + "=" * 80)
print("Interpretation:")
print("- If nOTAft=480 means 8 hours, then it's stored in MINUTES (480/60=8)")
print("- If nOTAft=8 means 8 hours, then it's stored directly in HOURS")
print("=" * 80)
