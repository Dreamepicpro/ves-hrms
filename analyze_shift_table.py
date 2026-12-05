import pyodbc

# Connect to eHR database
conn = pyodbc.connect('DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;')
cursor = conn.cursor()

print("=" * 80)
print("SHIFT TABLE ANALYSIS - eHR DATABASE")
print("=" * 80)

# 1. Get Shift table structure - all columns
print("\n1. SHIFT TABLE STRUCTURE (All Columns)")
print("-" * 80)
cursor.execute("SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, IS_NULLABLE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'Shift' ORDER BY ORDINAL_POSITION")
columns = cursor.fetchall()
print(f"\nTotal Columns: {len(columns)}\n")
for col in columns:
    max_len = f"({col[2]})" if col[2] else ""
    print(f"  {col[0]:<20} {col[1]:<15} {max_len:<10} Nullable: {col[3]}")

# 2. Get sample data from Shift table (TOP 5)
print("\n\n2. SAMPLE DATA - TOP 5 ROWS FROM SHIFT TABLE")
print("-" * 80)
cursor.execute("SELECT TOP 5 * FROM Shift")
rows = cursor.fetchall()
col_names = [desc[0] for desc in cursor.description]
print("\nColumn Names:")
print(", ".join(col_names))
print("\nData:")
for i, row in enumerate(rows, 1):
    print(f"\nRow {i}:")
    for j, col in enumerate(col_names):
        print(f"  {col}: {row[j]}")

# 3. Get shift details with specific fields (using correct column names)
print("\n\n3. SHIFT DETAILS (All Records with Key Fields)")
print("-" * 80)
cursor.execute("""
    SELECT nShift_id, vShift, vSrtName, vFrm, vTo, nHrs, nOTAft, nShiftType 
    FROM Shift 
    ORDER BY nShift_id
""")
shift_rows = cursor.fetchall()
print(f"\nTotal Shifts: {len(shift_rows)}\n")
print(f"{'ID':<5} {'Shift Name':<25} {'Short':<10} {'From':<10} {'To':<10} {'Hours':<8} {'OT After':<10} {'ShiftType':<10}")
print("-" * 100)
for row in shift_rows:
    print(f"{str(row[0]) if row[0] else 'NULL':<5} {str(row[1])[:24] if row[1] else 'NULL':<25} {str(row[2])[:9] if row[2] else 'NULL':<10} {str(row[3])[:9] if row[3] else 'NULL':<10} {str(row[4])[:9] if row[4] else 'NULL':<10} {str(row[5]) if row[5] is not None else 'NULL':<8} {str(row[6]) if row[6] is not None else 'NULL':<10} {str(row[7]) if row[7] is not None else 'NULL':<10}")

# 4. Check employee shift assignments
print("\n\n4. EMPLOYEE SHIFT ASSIGNMENTS (Sample)")
print("-" * 80)
cursor.execute("""
    SELECT TOP 10 vEmpNo, vName, nSid 
    FROM Eview 
    WHERE nSid IS NOT NULL
    ORDER BY vEmpNo
""")
emp_rows = cursor.fetchall()
print(f"\nTotal Employees with Shifts in Sample: {len(emp_rows)}\n")
print(f"{'Emp No':<15} {'Name':<40} {'Shift ID':<10}")
print("-" * 70)
for row in emp_rows:
    print(f"{str(row[0])[:14] if row[0] else 'NULL':<15} {str(row[1])[:39] if row[1] else 'NULL':<40} {str(row[2]) if row[2] is not None else 'NULL':<10}")

# 5. Summary statistics
print("\n\n5. SUMMARY STATISTICS")
print("-" * 80)
cursor.execute("SELECT COUNT(*) FROM Shift")
total_shifts = cursor.fetchone()[0]
cursor.execute("SELECT COUNT(DISTINCT nSid) FROM Eview WHERE nSid IS NOT NULL")
shifts_in_use = cursor.fetchone()[0]
cursor.execute("SELECT COUNT(*) FROM Eview WHERE nSid IS NOT NULL")
employees_with_shifts = cursor.fetchone()[0]

print(f"Total Shifts Defined: {total_shifts}")
print(f"Shifts Currently Assigned to Employees: {shifts_in_use}")
print(f"Total Employees with Shift Assignments: {employees_with_shifts}")

# 6. Check if Shift table has any NULL values in key fields
print("\n\n6. DATA QUALITY CHECK")
print("-" * 80)
cursor.execute("SELECT COUNT(*) FROM Shift WHERE vFrm IS NULL OR vTo IS NULL OR nHrs IS NULL")
null_timings = cursor.fetchone()[0]
print(f"Shifts with NULL timing data (vFrm/vTo/nHrs): {null_timings}")

conn.close()
print("\n" + "=" * 80)
print("Analysis Complete")
print("=" * 80)
