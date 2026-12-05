import pyodbc
conn = pyodbc.connect(r'DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123')
c = conn.cursor()

# EExperience
try:
    c.execute('SELECT TOP 1 * FROM EExperience')
    print('EExperience:', [x[0] for x in c.description])
    c.execute('SELECT COUNT(*) FROM EExperience WHERE Live=1')
    print('  count:', c.fetchone()[0])
except Exception as e:
    print('EExperience:', e)

# ELanguage
try:
    c.execute('SELECT TOP 1 * FROM ELanguage')
    print('ELanguage:', [x[0] for x in c.description])
    c.execute('SELECT COUNT(*) FROM ELanguage WHERE Live=1')
    print('  count:', c.fetchone()[0])
except Exception as e:
    print('ELanguage:', e)

# Language Master
try:
    c.execute('SELECT * FROM Language WHERE Live=1')
    print('Language master:')
    for r in c.fetchall():
        print(' ', r[0], r[1])
except Exception as e:
    print('Language:', e)

# WorkingBranch
try:
    c.execute('SELECT nWrkBranch_id, vWBranch FROM WorkingBranch WHERE Live=1')
    print('WorkingBranch:')
    for r in c.fetchall():
        print(' ', r[0], r[1])
except Exception as e:
    print('WorkingBranch:', e)

# Employee resign columns
c.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='Employee' ORDER BY ORDINAL_POSITION")
all_cols = [r[0] for r in c.fetchall()]
resign_cols = [col for col in all_cols if any(x in col.lower() for x in ['resign', 'dol', 'lock', 'confirm', 'notice', 'form', 'settle', 'ff'])]
print('Employee resign-related cols:', resign_cols)

# Eview resign columns
c.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='Eview' ORDER BY ORDINAL_POSITION")
ev_cols = [r[0] for r in c.fetchall()]
ev_res = [col for col in ev_cols if any(x in col.lower() for x in ['resign', 'dol', 'lock', 'confirm', 'notice', 'form', 'settle', 'ff'])]
print('Eview resign cols:', ev_res)

# Sample experience data
try:
    c.execute('SELECT TOP 3 * FROM EExperience WHERE Live=1')
    for r in c.fetchall():
        print('ExpSample:', list(r))
except:
    pass

# Sample language data
try:
    c.execute('SELECT TOP 3 * FROM ELanguage WHERE Live=1')
    for r in c.fetchall():
        print('LangSample:', list(r))
except:
    pass

# EmployeeCompany columns
c.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='EmployeeCompany' ORDER BY ORDINAL_POSITION")
print('EmployeeCompany cols:', [r[0] for r in c.fetchall()])

# EAmenities table
try:
    c.execute('SELECT TOP 1 * FROM EAmenities')
    print('EAmenities:', [x[0] for x in c.description])
except Exception as e:
    print('EAmenities:', e)

conn.close()
