"""Test eHR Shift table and API endpoints"""
from engine.Db_connection import get_ehr_db_connection

print("=== Testing eHR Shift Table Connection ===")
conn = get_ehr_db_connection()
if not conn:
    print("[FAIL] Failed to connect to eHR database")
    exit(1)

cursor = conn.cursor()
cursor.execute("SELECT TOP 5 nShift_id, vShift, nhrs, nOTAft FROM Shift WHERE Live = 1")
rows = cursor.fetchall()

print(f"\n[OK] Found {len(rows)} active shifts:")
for r in rows:
    print(f"  - ID {r['nShift_id']}: {r['vShift']} ({r['nhrs']}h, OT after {r['nOTAft']}h)")

conn.close()
print("\n[OK] eHR Shift table is accessible!")
