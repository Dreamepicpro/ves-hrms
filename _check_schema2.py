import pyodbc
conn = pyodbc.connect(r'DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123')
c = conn.cursor()

# WorkingBranch without Live filter
try:
    c.execute('SELECT TOP 5 * FROM WorkingBranch')
    print('WorkingBranch:', [x[0] for x in c.description])
    for r in c.fetchall():
        print(' ', r[0], r[1])
except Exception as e:
    print('WorkingBranch error:', e)

# Search for language-like tables
c.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME LIKE '%Lang%' OR TABLE_NAME LIKE '%lang%'")
print('Language tables:', [r[0] for r in c.fetchall()])

# Search for all tables that start with E (employee sub-tables)
c.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME LIKE 'E%' ORDER BY TABLE_NAME")
print('E-tables:', [r[0] for r in c.fetchall()])

# Check Employee table for amenity columns
c.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='Employee' ORDER BY ORDINAL_POSITION")
emp_cols = [r[0] for r in c.fetchall()]
amenity_cols = [col for col in emp_cols if any(x in col.lower() for x in ['hostel', 'bus', 'canteen', 'breakfast', 'lunch', 'dinner', 'transport', 'room', 'amen', 'acc', 'meal'])]
print('Employee amenity cols:', amenity_cols)

# Check for nOT, nAttInc, nLateDed, nCompOff, etc.
payroll_cols = [col for col in emp_cols if any(x in col.lower() for x in ['ot', 'attinc', 'late', 'compoff', 'weekoff', 'shift', 'bonus', 'gratu', 'pt', 'el', 'leave', 'grace'])]
print('Employee payroll setting cols:', payroll_cols)

# Check Employee table for relation/marital columns
rel_cols = [col for col in emp_cols if any(x in col.lower() for x in ['relation', 'single', 'marit', 'dom'])]
print('Employee relation/marital cols:', rel_cols)

# Get sample Employee columns more broadly
print('ALL Employee columns:', emp_cols)

# Check EmployeeCompany amenity columns
c.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='EmployeeCompany' ORDER BY ORDINAL_POSITION")
ec_cols = [r[0] for r in c.fetchall()]
ec_amenity = [col for col in ec_cols if any(x in col.lower() for x in ['hostel', 'bus', 'room', 'canteen'])]
print('EmployeeCompany amenity cols:', ec_amenity)

conn.close()
