import pyodbc

# Connect to source (eHR) and destination (ves_hrms)
ehr_conn = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=eHR;'
    'UID=sa;'
    'PWD=Ehr@123;'
)
ves_conn = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=ves_hrms;'
    'UID=sa;'
    'PWD=Ehr@123;',
    autocommit=True
)

ehr_cursor = ehr_conn.cursor()
ves_cursor = ves_conn.cursor()

print("Migrating Designations from eHR to ves_hrms...")
print("=" * 60)

# Get all designations from eHR
ehr_cursor.execute("SELECT nDesig_id, vDesignation, vShort FROM Designation WHERE Live = 1")
designations = ehr_cursor.fetchall()
print(f"Found {len(designations)} active designations in eHR")

# Insert into designations table
migrated = 0
for desig_id, desig_name, short_name in designations:
    if desig_id and desig_name:
        try:
            ves_cursor.execute("""
                INSERT INTO designations (designation_id, designation_name, description)
                SELECT ?, ?, ?
                WHERE NOT EXISTS (SELECT 1 FROM designations WHERE designation_id = ?)
            """, (desig_id, desig_name, short_name, desig_id))
            if ves_cursor.rowcount > 0:
                migrated += 1
        except Exception as e:
            print(f"  Error inserting {desig_name}: {e}")

print(f"Migrated {migrated} designations to 'designations' table")

# Also populate master_designations
ves_cursor.execute("""
    INSERT INTO master_designations (designation_name, designation_code, is_active)
    SELECT d.designation_name, 'DES' + CAST(d.designation_id AS VARCHAR), 1
    FROM designations d
    WHERE NOT EXISTS (SELECT 1 FROM master_designations m WHERE m.designation_name = d.designation_name)
""")
print(f"Added {ves_cursor.rowcount} designations to 'master_designations' table")

# Verify
ves_cursor.execute("SELECT COUNT(*) FROM designations")
print(f"\nFinal designations count: {ves_cursor.fetchone()[0]}")
ves_cursor.execute("SELECT COUNT(*) FROM master_designations")
print(f"Final master_designations count: {ves_cursor.fetchone()[0]}")

ehr_conn.close()
ves_conn.close()
print("\nDone!")
