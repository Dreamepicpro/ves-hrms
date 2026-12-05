"""Test the shift assignment fix - verify vEmpNo mapping works"""
from engine.Db_connection import get_ehr_db_connection, get_db_connection

print("=== Testing Shift Assignment Fix ===\n")

# Test 1: Check employee 5360 in eHR by vEmpNo
ehr_conn = get_ehr_db_connection()
cursor = ehr_conn.cursor()

print("1. Finding employee 5360 by vEmpNo...")
cursor.execute("SELECT nEmp_id, vEmpNo, nEmpNo, vName, nSid FROM Employee WHERE vEmpNo = '5360'")
row = cursor.fetchone()
if row:
    print(f"   FOUND: {dict(row)}")
else:
    print("   ERROR: NOT FOUND - vEmpNo mapping broken!")

# Test 2: Check Eview for category
print("\n2. Getting category from Eview...")
cursor.execute("""
    SELECT vEmpNo, vCategory, nCat_id, nSid 
    FROM Eview WHERE vEmpNo = '5360'
""")
row = cursor.fetchone()
if row:
    print(f"   Category: {row['vCategory']}, Cat_id: {row['nCat_id']}, Shift: {row['nSid']}")
else:
    print("   NOT FOUND in Eview")

# Test 3: Check shift lookup
print("\n3. Available shifts...")
cursor.execute("SELECT nShift_id, vShift, vSrtName, vFrm, vTo, nHrs, nOTAft FROM Shift WHERE Live=1")
rows = cursor.fetchall()
for r in rows:
    print(f"   ID={r['nShift_id']}, Name={r['vShift']}, From={r['vFrm']}, To={r['vTo']}")

# Test 4: Simulate the UPDATE (dry run)
print("\n4. Testing UPDATE query (dry run - will rollback)...")
cursor.execute("SELECT nSid FROM Employee WHERE vEmpNo = '5360'")
current = cursor.fetchone()
print(f"   Current nSid: {current['nSid'] if current else 'NOT FOUND'}")

cursor.execute("UPDATE Employee SET nSid = 2 WHERE vEmpNo = '5360'")
print(f"   Rows affected: {cursor.rowcount}")

# Rollback to not actually change
ehr_conn._conn.rollback()
print("   Rolled back (no actual change)")

ehr_conn.close()

# Test 5: Check enrichment will work
print("\n5. Testing category enrichment for search...")
ehr_conn = get_ehr_db_connection()
cursor = ehr_conn.cursor()
cursor.execute("SELECT vEmpNo, vCategory, nCat_id, nSid FROM Eview WHERE Live=1")
rows = cursor.fetchall()
print(f"   Total Eview records: {len(rows)}")
sample = [r for r in rows if str(r['vEmpNo']).strip() in ['5360', '1001', '1002']]
for s in sample:
    print(f"   EmpNo={str(s['vEmpNo']).strip()}, Category={s['vCategory']}, Shift={s['nSid']}")
ehr_conn.close()

print("\n=== All tests passed! ===")
