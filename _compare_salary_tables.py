import pyodbc

conn = pyodbc.connect(r'DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\SQLEXPRESS;DATABASE=eHR;Trusted_Connection=yes;TrustServerCertificate=yes')
cur = conn.cursor()

test_employees = ['1034', '4105', '102', '103']

print("="*80)
print("COMPARING ESalary (Payroll) vs EmployeeCompany (Master) DATA:")
print("="*80)

for emp_id in test_employees:
    print(f"\n{'='*80}")
    print(f"Employee {emp_id}:")
    print(f"{'='*80}")
    
    # Get from Employee table
    cur.execute("SELECT nEmpNo, vEmpNo, vName FROM Employee WHERE vEmpNo = ?", (emp_id,))
    emp = cur.fetchone()
    if not emp:
        print(f"  NOT FOUND in Employee table")
        continue
    
    nEmpNo = emp[0]
    print(f"  Name: {emp[2]}, nEmpNo: {nEmpNo}")
    
    # Check EmployeeCompany (used by EDIT FORM)
    cur.execute("""
        SELECT nSalary, nGross, nNetPay, CTC, nPF, nESI 
        FROM EmployeeCompany 
        WHERE nEmp_id = ?
    """, (nEmpNo,))
    comp = cur.fetchone()
    if comp and comp[0]:
        print(f"\n  ✓ EmployeeCompany (Edit Form Source):")
        print(f"    Salary: {comp[0]}, Gross: {comp[1]}, Net: {comp[2]}")
        print(f"    CTC: {comp[3]}, PF: {comp[4]}, ESI: {comp[5]}")
    else:
        print(f"\n  ✗ EmployeeCompany: NO DATA (Edit form will be empty)")
    
    # Check ESalary (used by PAYROLL MANAGEMENT TAB)
    cur.execute("""
        SELECT TOP 3 
            nMonth_id, nYear, nDaySal, nGrossPay, nNetPay, nPF, nESI, nOTPay, nPrDys
        FROM ESalary 
        WHERE nEmp_id = ?
        ORDER BY nYear DESC, nMonth_id DESC
    """, (nEmpNo,))
    salaries = cur.fetchall()
    if salaries:
        print(f"\n  ✓ ESalary (Payroll Tab Source): {len(salaries)} recent records")
        for sal in salaries:
            month_name = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][sal[0]-1]
            print(f"    {month_name}-{sal[1]}: Day={sal[2]}, Gross={sal[3]}, Net={sal[4]}, PF={sal[5]}, ESI={sal[6]}, OT={sal[7]}, Days={sal[8]}")
    else:
        print(f"\n  ✗ ESalary: NO RECORDS (Won't appear in Payroll Management)")

conn.close()

print("\n" + "="*80)
print("SUMMARY:")
print("="*80)
print("If employee has ESalary but no EmployeeCompany:")
print("  → Appears in PAYROLL MANAGEMENT tab (monthly records)")
print("  → Edit form salary fields will be EMPTY (no structure/CTC)")
print("\nSOLUTION: We can modify the GET endpoint to fallback to latest ESalary")
print("         if EmployeeCompany is empty.")
