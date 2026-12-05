import pyodbc

conn = pyodbc.connect(r'DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\SQLEXPRESS;DATABASE=eHR;Trusted_Connection=yes;TrustServerCertificate=yes')
cur = conn.cursor()

# Get employees in Jan 2026 payroll (recent month)
cur.execute("""
    SELECT TOP 5
        e.vEmpNo, e.vName, 
        s.nGrossPay, s.nNetPay,
        ec.nSalary, ec.nGross, ec.nNetPay as MasterNet, ec.CTC
    FROM ESalary s
    INNER JOIN Employee e ON s.nEmp_id = e.nEmpNo
    LEFT JOIN EmployeeCompany ec ON s.nEmp_id = ec.nEmp_id
    WHERE s.nMonth_id = 1 AND s.nYear = 2026 AND s.nNetPay > 0
    ORDER BY e.vEmpNo
""")

print("="*80)
print("RECENT PAYROLL (Jan 2026) - First 5 Employees:")
print("="*80)
print("Checking if they have both ESalary (Payroll) and EmployeeCompany (Master)\n")

rows = cur.fetchall()
for row in rows:
    emp_id, name, payroll_gross, payroll_net, master_sal, master_gross, master_net, ctc = row
    print(f"Employee {emp_id} - {name}")
    print(f"  Payroll (ESalary):         Gross={payroll_gross:,.0f}, Net={payroll_net:,.0f}")
    print(f"  Master (EmployeeCompany):  Salary={master_sal or 'MISSING'}, Gross={master_gross or 'MISSING'}, Net={master_net or 'MISSING'}, CTC={ctc or 'MISSING'}")
    if master_sal:
        print(f"  ✓ Edit form WILL show salary data")
    else:
        print(f"  ✗ Edit form salary will be EMPTY")
    print()

conn.close()

# Also check in ves_hrms
conn2 = pyodbc.connect(r'DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\SQLEXPRESS;DATABASE=ves_hrms;Trusted_Connection=yes;TrustServerCertificate=yes')
cur2 = conn2.cursor()

print("="*80)
print("Can these be tested in the UI?")
print("="*80)
for row in rows:
    emp_id = row[0]
    cur2.execute("SELECT employee_id, full_name FROM users WHERE employee_id = ?", (emp_id,))
    hrms = cur2.fetchone()
    if hrms:
        print(f"  ✓ Employee {emp_id} ({row[1]}) - CAN edit in UI")
    else:
        print(f"  ✗ Employee {emp_id} NOT in ves_hrms")

conn2.close()
