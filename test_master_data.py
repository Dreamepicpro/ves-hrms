"""Comprehensive test: check what master tables exist and what data is returned"""
import json
from engine.Db_connection import get_db_connection, get_ehr_db_connection

print("=" * 60)
print("MASTER DATA (ves_hrms SQL Server database)")
print("=" * 60)

conn = get_db_connection()
cursor = conn.cursor()

# List all tables
cursor.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE='BASE TABLE' AND TABLE_NAME LIKE 'master%' ORDER BY TABLE_NAME")
tables = cursor.fetchall()
print("\nMaster tables found:")
for t in tables:
    print(f"  - {dict(t)['TABLE_NAME']}")

# Check each master table
for table_name in ['master_departments', 'master_designations', 'master_branches', 'master_divisions']:
    print(f"\n--- {table_name} ---")
    try:
        cursor.execute(f"SELECT TOP 3 * FROM {table_name}")
        cols = [col[0] for col in cursor._cursor.description]
        print(f"  Columns: {cols}")
        rows = cursor.fetchall()
        print(f"  Row count (top 3): {len(rows)}")
        for r in rows:
            print(f"  Data: {dict(r)}")
    except Exception as e:
        print(f"  ERROR: {e}")

conn.close()

print("\n" + "=" * 60)
print("LOOKUP DATA (eHR SQL Server database)")
print("=" * 60)

ehr_conn = get_ehr_db_connection()
cursor = ehr_conn.cursor()

# Test blood groups
print("\n--- BloodGroup ---")
try:
    cursor.execute("SELECT TOP 5 * FROM BloodGroup")
    cols = [col[0] for col in cursor._cursor.description]
    print(f"  Columns: {cols}")
    rows = cursor.fetchall()
    for r in rows:
        print(f"  Data: {dict(r)}")
except Exception as e:
    print(f"  ERROR: {e}")

ehr_conn.close()

print("\n" + "=" * 60)
print("FIELD NAME MISMATCH CHECK")
print("=" * 60)

# What frontend expects vs what backend returns
checks = {
    'departments': {'frontend_expects': 'department_name', 'backend_returns': 'dept_name'},
    'designations': {'frontend_expects': 'designation_name', 'backend_returns': 'designation_name'},
    'branches': {'frontend_expects': 'branch_name', 'backend_returns': 'branch_name'},
    'divisions': {'frontend_expects': 'division_name', 'backend_returns': 'division_name'},
}

for name, info in checks.items():
    match = "✅ MATCH" if info['frontend_expects'] == info['backend_returns'] else "❌ MISMATCH"
    print(f"  {name}: frontend expects '{info['frontend_expects']}', backend returns '{info['backend_returns']}' {match}")

print("\nDone!")
