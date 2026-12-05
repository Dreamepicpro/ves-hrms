"""
Complete exploration of eHR and eAdmin databases for employee profile implementation.
"""
import pyodbc

def query_db(db, sql):
    conn = pyodbc.connect(f'DRIVER={{SQL Server}};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE={db};UID=sa;PWD=Ehr@123;')
    cursor = conn.cursor()
    cursor.execute(sql)
    cols = [c[0] for c in cursor.description] if cursor.description else []
    rows = cursor.fetchall()
    conn.close()
    return cols, rows

# ======= 1. ALL TABLES IN eHR =======
print("=" * 80)
print("ALL TABLES IN eHR DATABASE")
print("=" * 80)
_, rows = query_db('eHR', "SELECT name FROM sys.tables ORDER BY name")
for r in rows:
    print(f"  {r[0]}")

# ======= 2. ALL TABLES IN eAdmin =======
print("\n" + "=" * 80)
print("ALL TABLES IN eAdmin DATABASE")
print("=" * 80)
_, rows = query_db('eAdmin', "SELECT name FROM sys.tables ORDER BY name")
for r in rows:
    print(f"  {r[0]}")

# ======= 3. EMPLOYEE TABLE SCHEMA =======
for tbl in ['Employee', 'EmployeeCompany', 'EProofNos', 'EContact', 'EAddress', 
            'EExperience', 'EQualification', 'ELanguage', 'EResign', 'EAmenities']:
    print(f"\n{'=' * 80}")
    print(f"TABLE: {tbl}")
    print(f"{'=' * 80}")
    try:
        cols, rows = query_db('eHR', f"SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = '{tbl}' ORDER BY ORDINAL_POSITION")
        for r in rows:
            print(f"  {r[0]:30s} {r[1]:15s} {str(r[2] or ''):>5s}")
    except Exception as e:
        print(f"  ERROR: {e}")

# ======= 4. EVIEW (view or table) =======
print(f"\n{'=' * 80}")
print("EVIEW COLUMNS")
print(f"{'=' * 80}")
try:
    # Try as table first
    cols, rows = query_db('eHR', "SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'Eview' ORDER BY ORDINAL_POSITION")
    if not rows:
        # Try as view
        cols, rows = query_db('eHR', "SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'evr' ORDER BY ORDINAL_POSITION")
    for r in rows:
        print(f"  {r[0]:30s} {r[1]:15s} {str(r[2] or ''):>5s}")
except Exception as e:
    print(f"  ERROR: {e}")

# ======= 5. MASTER/LOOKUP TABLES in eAdmin =======
print(f"\n{'=' * 80}")
print("MASTER TABLES (eAdmin)")
print(f"{'=' * 80}")
for tbl in ['Category', 'Division', 'Department', 'Designation', 'Branch', 'BloodGroup',
            'Grade', 'Level', 'Section', 'JobRole', 'Bank', 'AccountType', 'City',
            'Contractor', 'Shift', 'WorkingBranch', 'RelationType']:
    print(f"\n--- {tbl} ---")
    # Try multiple naming conventions
    found = False
    for db in ['eAdmin', 'eHR']:
        for prefix in ['', 'T', 'n', 'tbl']:
            try_name = f"{prefix}{tbl}"
            try:
                _, check = query_db(db, f"SELECT TOP 1 * FROM [{try_name}]")
                if check is not None:
                    cols2, rows2 = query_db(db, f"SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = '{try_name}' ORDER BY ORDINAL_POSITION")
                    print(f"  Found: [{db}].[{try_name}]")
                    print(f"  Schema: {[r[0] for r in rows2]}")
                    _, data = query_db(db, f"SELECT TOP 10 * FROM [{try_name}]")
                    for d in data[:8]:
                        print(f"    {list(d)}")
                    found = True
                    break
            except:
                pass
        if found:
            break
    if not found:
        print(f"  NOT FOUND in either database")

# ======= 6. TPFNo table =======
print(f"\n{'=' * 80}")
print("TPFNo TABLE")
print(f"{'=' * 80}")
try:
    cols, rows = query_db('eHR', "SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'TPFNo' ORDER BY ORDINAL_POSITION")
    for r in rows:
        print(f"  {r[0]:30s} {r[1]}")
except Exception as e:
    print(f"  ERROR: {e}")

# ======= 7. nesi table =======
print(f"\n{'=' * 80}")
print("nesi TABLE")
print(f"{'=' * 80}")
try:
    cols, rows = query_db('eHR', "SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'nesi' ORDER BY ORDINAL_POSITION")
    for r in rows:
        print(f"  {r[0]:30s} {r[1]}")
except Exception as e:
    print(f"  ERROR: {e}")

# ======= 8. SAMPLE EMPLOYEE WITH ALL DATA =======
print(f"\n{'=' * 80}")
print("SAMPLE EMPLOYEE DATA (nEmp_id=2)")
print(f"{'=' * 80}")
for tbl in ['Employee', 'EmployeeCompany', 'EProofNos', 'EContact', 'EAddress']:
    print(f"\n--- {tbl} ---")
    try:
        cols, rows = query_db('eHR', f"SELECT * FROM [{tbl}] WHERE nEmp_id = 2")
        if rows:
            for i, c in enumerate(cols):
                print(f"  {c:30s} = {rows[0][i]}")
        else:
            print("  No data")
    except Exception as e:
        print(f"  ERROR: {e}")

# ======= 9. Eview sample =======
print(f"\n{'=' * 80}")
print("EVIEW SAMPLE (nEmp_id=2)")
print(f"{'=' * 80}")
try:
    cols, rows = query_db('eHR', "SELECT TOP 1 * FROM Eview WHERE nEmp_id = 2")
    if rows:
        for i, c in enumerate(cols):
            print(f"  {c:30s} = {rows[0][i]}")
except Exception as e:
    print(f"  ERROR: {e}")
