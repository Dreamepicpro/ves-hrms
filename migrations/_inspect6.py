"""Find which underlying table stores nDept_id/nDesig_id/nCat_id/nDivision_id for an employee."""
import pyodbc

c = pyodbc.connect("DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123;")
cur = c.cursor()

# What's the Eview definition? sql_modules holds VIEW definitions.
print("--- Eview view definition (snippet) ---")
cur.execute(
    """
    SELECT TOP 1 m.definition FROM sys.sql_modules m
    JOIN sys.objects o ON o.object_id = m.object_id
    WHERE o.name = 'Eview'
    """
)
row = cur.fetchone()
if row:
    body = row[0]
    # Print first 4000 chars
    print(body[:4000])
    print("...")
    print(f"\n(total length: {len(body)} chars)")
else:
    print("  Not found")

# Check EmployeeCompany for FK columns
print("\n\n--- EmployeeCompany columns related to dept/desig/cat/div/shift ---")
cur.execute(
    """
    SELECT COLUMN_NAME, DATA_TYPE
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'EmployeeCompany'
      AND (COLUMN_NAME LIKE '%Dept%' OR COLUMN_NAME LIKE '%Desig%'
           OR COLUMN_NAME LIKE '%Cat%' OR COLUMN_NAME LIKE '%Div%'
           OR COLUMN_NAME LIKE '%Shift%' OR COLUMN_NAME LIKE '%Sid%'
           OR COLUMN_NAME LIKE 'nEmp%')
    ORDER BY ORDINAL_POSITION
    """
)
for r in cur.fetchall():
    print(f"  {r}")

# Sample EmployeeCompany row
print("\n--- Sample EmployeeCompany row for EmpNo='1001' ---")
cur.execute(
    """
    SELECT TOP 1 ec.*
    FROM EmployeeCompany ec
    JOIN Employee e ON e.nEmp_id = ec.nEmp_id
    WHERE e.vEmpNo = '1001'
    """
)
desc = cur.description
row = cur.fetchone()
if row:
    for i, val in enumerate(row):
        col = desc[i][0]
        if any(k in col.lower() for k in ['dept','desig','cat','div','shift','sid','emp']):
            print(f"  {col:30} = {val}")

# Confirm Employee table doesn't store these
print("\n--- Employee columns related to dept/desig/cat/div/shift ---")
cur.execute(
    """
    SELECT COLUMN_NAME, DATA_TYPE
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'Employee'
      AND (COLUMN_NAME LIKE '%Dept%' OR COLUMN_NAME LIKE '%Desig%'
           OR COLUMN_NAME LIKE '%Cat%' OR COLUMN_NAME LIKE '%Div%'
           OR COLUMN_NAME LIKE '%Shift%' OR COLUMN_NAME LIKE '%Sid%')
    ORDER BY ORDINAL_POSITION
    """
)
for r in cur.fetchall():
    print(f"  {r}")

c.close()
