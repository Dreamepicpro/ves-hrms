import pyodbc
conn = pyodbc.connect(r'DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\SQLEXPRESS;DATABASE=eHR;UID=sa;PWD=Ehr@123')
c = conn.cursor()

# EmpLanguages table
try:
    c.execute('SELECT TOP 1 * FROM EmpLanguages')
    print('EmpLanguages:', [x[0] for x in c.description])
    c.execute('SELECT COUNT(*) FROM EmpLanguages')
    print('  count:', c.fetchone()[0])
except Exception as e:
    print('EmpLanguages:', e)

# Languages master table
try:
    c.execute('SELECT TOP 10 * FROM Languages')
    print('Languages master:', [x[0] for x in c.description])
    for r in c.fetchall():
        print(' ', list(r))
except Exception as e:
    print('Languages:', e)

# EmpAmenities table
try:
    c.execute('SELECT TOP 1 * FROM EmpAmenities')
    print('EmpAmenities:', [x[0] for x in c.description])
    c.execute('SELECT COUNT(*) FROM EmpAmenities')
    print('  count:', c.fetchone()[0])
except Exception as e:
    print('EmpAmenities:', e)

# EmpCanteen
try:
    c.execute('SELECT TOP 1 * FROM EmpCanteen')
    print('EmpCanteen:', [x[0] for x in c.description])
except Exception as e:
    print('EmpCanteen:', e)

# EmpBus
try:
    c.execute('SELECT TOP 1 * FROM EmpBus')
    print('EmpBus:', [x[0] for x in c.description])
except Exception as e:
    print('EmpBus:', e)

# Check Hostel/Room tables
for tbl in ['Hostel', 'HostelRoom', 'Room', 'Rooms']:
    try:
        c.execute(f'SELECT TOP 3 * FROM {tbl}')
        print(f'{tbl}:', [x[0] for x in c.description])
        for r in c.fetchall():
            print(' ', list(r))
    except:
        pass

# Check TBank for bank lookup
try:
    c.execute('SELECT TOP 5 * FROM TBank')
    print('TBank:', [x[0] for x in c.description])
    for r in c.fetchall():
        print(' ', list(r)[:5])
except Exception as e:
    print('TBank:', e)

# PSLanguage
try:
    c.execute('SELECT TOP 5 * FROM PSLanguage')
    print('PSLanguage:', [x[0] for x in c.description])
    for r in c.fetchall():
        print(' ', list(r))
except Exception as e:
    print('PSLanguage:', e)

conn.close()
