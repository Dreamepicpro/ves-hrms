import pyodbc

conn = pyodbc.connect(r'DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\SQLEXPRESS;DATABASE=eHR;Trusted_Connection=yes;TrustServerCertificate=yes')
cur = conn.cursor()

# Find employees with ESalary but NO EmployeeCompany
cur.execute("""
    SELECT DISTINCT TOP 10
        e.vEmpNo, e.vName,
        s.nDaySal, s.nGrossPay, s.nNetPay, s.nPF, s.nESI,
        s.nMonth_id, s.nYear
    FROM ESalary s
    INNER JOIN Employee e ON s.nEmp_id = e.nEmpNo
    LEFT JOIN EmployeeCompany ec ON s.nEmp_id = ec.nEmp_id
    WHERE s.nYear >= 2025
      AND s.nNetPay > 0
      AND (ec.nEmp_id IS NULL OR ec.nSalary IS NULL)
    ORDER BY s.nYear DESC, s.nMonth_id DESC
""")

print("="*80)
print("EMPLOYEES WITH PAYROLL RECORDS BUT NO SALARY MASTER:")
print("="*80)
print("(These appear in Payroll Management but Edit form salary is empty)")
print("="*80)

rows = cur.fetchall()
if rows:
    for row in rows:
        month_name = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][row[7]-1]
        print(f"\nEmployee {row[0]} - {row[1]}")
        print(f"  Latest Payroll: {month_name}-{row[8]}")
        print(f"  Day Salary: {row[2]}, Gross: {row[3]}, Net: {row[4]}")
        print(f"  PF: {row[5]}, ESI: {row[6]}")
        print(f"  → Shows in Payroll tab, but Edit form will be empty!")
else:
    print("\nNo such employees found.")
    print("All employees with payroll records also have EmployeeCompany data.")

# Also check: do these exist in ves_hrms?
conn2 = pyodbc.connect(r'DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\SQLEXPRESS;DATABASE=ves_hrms;Trusted_Connection=yes;TrustServerCertificate=yes')
cur2 = conn2.cursor()

if rows:
    print("\n" + "="*80)
    print("Checking ves_hrms existence:")
    print("="*80)
    for row in rows:
        emp_id = row[0]
        cur2.execute("SELECT employee_id FROM users WHERE employee_id = ?", (emp_id,))
        if cur2.fetchone():
            print(f"  ✓ Employee {emp_id} exists in ves_hrms (can be edited)")
        else:
            print(f"  ✗ Employee {emp_id} NOT in ves_hrms")

conn.close()
conn2.close()
