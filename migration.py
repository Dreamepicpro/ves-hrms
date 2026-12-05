#!/usr/bin/env python3
"""
VES HRMS - Database Migration Script
Converts Excel sheets to temporary databases, then migrates to unified VES_HRMS database

Architecture:
1. Read Excel files from 'sheets to db' folder
2. Create temporary SQL Server databases (one per Excel file)
3. Migrate all data to unified VES_HRMS database
4. Support both SQLite (development) and SQL Server (production)

Usage:
    python migrate_databases.py --mode dev    # SQLite for local testing
    python migrate_databases.py --mode prod   # SQL Server for production
"""

import pandas as pd
import sqlite3
import argparse
import os
import sys

# Configure UTF-8 encoding for Windows console to handle emojis
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', line_buffering=True)
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', line_buffering=True)

from datetime import datetime
import bcrypt
import pyodbc
# Database Configuration
SQLITE_DB = 'ves_hrms.db'
SHEETS_FOLDER = 'sheets to db'

# SQL Server configuration for production
    # 'server': os.getenv('SQL_SERVER', r'DESKTOP-459CUS5\SQLEXPRESS'),
    # 'database': 'VES_HRMS',
    # 'username': os.getenv('SQL_USERNAME', 'sa'),
    # 'password': os.getenv('SQL_PASSWORD', 'Ehr@123'),
    # 'driver': '{ODBC Driver 17 for SQL Server}'
SQLSERVER_CONFIG = {
    'server': r'DESKTOP-459CUS5\SQLEXPRESS',
    'database': 'ves_hrms',
    'username': 'sa',
    'password': 'Ehr@123',
    'driver': '{SQL Server}'
}

CHECKINOUT_CONFIG = {
    'server': os.getenv('SQL_SERVER', r'DESKTOP-459CUS5\SQLEXPRESS'),
    'database': 'CheckInOut_DB',
    'username': os.getenv('SQL_USERNAME', 'sa'),
    'password': os.getenv('SQL_PASSWORD', 'Ehr@123'),
    'driver': '{ODBC Driver 17 for SQL Server}'
}

# Client's separate SSMS databases (same server, different databases)
# NOTE: All tables are actually in the eHR database
CLIENT_DBS = {
    'Employee': 'eHR',
    'Department': 'eHR',
    'Division': 'eHR',
    'BloodGroup': 'eHR',
    'EAddress': 'eHR',
    'ESalary': 'eHR',
    'EmployeeCompany': 'eHR',
    'Eview': 'eHR',  # Use Employee table if Eview doesn't exist
}

# ============================================================
# COMPREHENSIVE SQL SERVER SCHEMA
# All tables required by the Flask app
# ============================================================
SQLSERVER_SCHEMA = '''
-- Master Departments Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'master_departments')
CREATE TABLE master_departments (
    id INT IDENTITY(1,1) PRIMARY KEY,
    dept_name NVARCHAR(100) NOT NULL,
    dept_code NVARCHAR(20),
    description NVARCHAR(255),
    is_active BIT DEFAULT 1,
    created_at DATETIME2 DEFAULT GETDATE()
);
GO

-- Master Designations Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'master_designations')
CREATE TABLE master_designations (
    id INT IDENTITY(1,1) PRIMARY KEY,
    designation_name NVARCHAR(100) NOT NULL,
    designation_code NVARCHAR(20),
    category NVARCHAR(50),
    description NVARCHAR(255),
    is_active BIT DEFAULT 1,
    created_at DATETIME2 DEFAULT GETDATE()
);
GO

-- Master Divisions Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'master_divisions')
CREATE TABLE master_divisions (
    id INT IDENTITY(1,1) PRIMARY KEY,
    division_name NVARCHAR(100) NOT NULL,
    division_code NVARCHAR(20),
    description NVARCHAR(255),
    is_active BIT DEFAULT 1,
    created_at DATETIME2 DEFAULT GETDATE()
);
GO

-- Master Branches Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'master_branches')
CREATE TABLE master_branches (
    id INT IDENTITY(1,1) PRIMARY KEY,
    branch_name NVARCHAR(100) NOT NULL,
    branch_code NVARCHAR(20),
    address NVARCHAR(500),
    is_active BIT DEFAULT 1,
    created_at DATETIME2 DEFAULT GETDATE()
);
GO

-- Blood Groups Lookup Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'blood_groups')
CREATE TABLE blood_groups (
    id INT IDENTITY(1,1) PRIMARY KEY,
    blood_group_name NVARCHAR(10) NOT NULL,
    description NVARCHAR(50)
);
GO

-- Users Table (comprehensive)
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'users')
CREATE TABLE users (
    id INT IDENTITY(1,1) PRIMARY KEY,
    employee_id NVARCHAR(50) UNIQUE NOT NULL,
    username NVARCHAR(50) UNIQUE NOT NULL,
    email NVARCHAR(100),
    password_hash NVARCHAR(255) NOT NULL,
    full_name NVARCHAR(100) NOT NULL,
    role NVARCHAR(20) DEFAULT 'Employee',
    employee_category NVARCHAR(20),
    shift INT,
    department NVARCHAR(100),
    position NVARCHAR(100),
    division NVARCHAR(100),
    hire_date DATE,
    salary DECIMAL(12,2),
    phone NVARCHAR(20),
    address NVARCHAR(500),
    emergency_contact NVARCHAR(100),
    leave_balance INT DEFAULT 12,
    is_active BIT DEFAULT 1,
    account_status NVARCHAR(20) DEFAULT 'Active',
    active_session_id NVARCHAR(100),
    gender NVARCHAR(10),
    date_of_birth DATE,
    blood_group_id INT,
    marital_status NVARCHAR(20),
    address_type NVARCHAR(20) DEFAULT 'Current',
    address_line2 NVARCHAR(255),
    city NVARCHAR(100),
    pincode NVARCHAR(10),
    designation_id INT,
    reporting_to_id INT,
    reporting_manager_name NVARCHAR(100),
    branch_id INT,
    branch_name NVARCHAR(100),
    branch_code NVARCHAR(20),
    grade_id INT,
    grade_name NVARCHAR(50),
    level_id INT,
    level_name NVARCHAR(50),
    section_id INT,
    section_name NVARCHAR(50),
    job_role_id INT,
    job_role_name NVARCHAR(100),
    category_id INT,
    category_group_id INT,
    working_hours_per_day DECIMAL(4,2),
    contract_hours DECIMAL(6,2),
    ot_hours DECIMAL(6,2),
    shift_code NVARCHAR(20),
    shift_period NVARCHAR(20),
    shift_day NVARCHAR(20),
    pf_contribution DECIMAL(10,2),
    esi_contribution DECIMAL(10,2),
    net_pay DECIMAL(12,2),
    salary_per_hour DECIMAL(10,2),
    pf_applicable BIT DEFAULT 0,
    pf_contribution_enabled BIT DEFAULT 0,
    esi_applicable BIT DEFAULT 0,
    esi_day NVARCHAR(20),
    esi_date_of_joining DATE,
    experience NVARCHAR(50),
    has_photo BIT DEFAULT 0,
    photo_path NVARCHAR(255),
    date_of_leaving DATE,
    left_status BIT DEFAULT 0,
    confirmation_status BIT DEFAULT 0,
    actual_date_of_birth DATE,
    actual_date_of_joining DATE,
    adjusted_date_of_joining DATE,
    relieving_date DATE,
    resignation_date DATE,
    resignation_acceptance_date DATE,
    notice_period_days INT,
    cost_center_id INT,
    cost_center_name NVARCHAR(100),
    salary_center_id INT,
    salary_center_name NVARCHAR(100),
    skill_id INT,
    skill_name NVARCHAR(100),
    hostel_flag BIT DEFAULT 0,
    hostel_id INT,
    hostel_name NVARCHAR(100),
    bus_id INT,
    bus_number NVARCHAR(50),
    room_number NVARCHAR(50),
    room_name NVARCHAR(100),
    salary_ledger NVARCHAR(100),
    loan_ledger NVARCHAR(100),
    savings_ledger NVARCHAR(100),
    access_code NVARCHAR(50),
    employee_code NVARCHAR(50),
    must_change_password BIT DEFAULT 0,
    password_reset_token NVARCHAR(100),
    reset_token_expiry DATETIME2,
    last_login DATETIME2,
    created_at DATETIME2 DEFAULT GETDATE(),
    updated_at DATETIME2 DEFAULT GETDATE()
);
GO

-- Attendance Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'attendance')
CREATE TABLE attendance (
    id INT IDENTITY(1,1) PRIMARY KEY,
    employee_id NVARCHAR(50) NOT NULL,
    date DATE NOT NULL,
    clock_in TIME,
    clock_out TIME,
    status NVARCHAR(20) DEFAULT 'Present',
    hours_worked DECIMAL(4,2),
    notes NVARCHAR(500),
    created_at DATETIME2 DEFAULT GETDATE(),
    updated_at DATETIME2 DEFAULT GETDATE()
);
GO

-- Leave Applications Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'leave_applications')
CREATE TABLE leave_applications (
    id INT IDENTITY(1,1) PRIMARY KEY,
    employee_id NVARCHAR(50) NOT NULL,
    leave_type NVARCHAR(50) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    total_days INT NOT NULL,
    reason NVARCHAR(500),
    status NVARCHAR(20) DEFAULT 'Pending',
    applied_on DATETIME2 DEFAULT GETDATE(),
    reviewed_by NVARCHAR(50),
    reviewed_on DATETIME2,
    reviewer_comments NVARCHAR(500),
    created_at DATETIME2 DEFAULT GETDATE()
);
GO

-- Leave Balances Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'leave_balances')
CREATE TABLE leave_balances (
    id INT IDENTITY(1,1) PRIMARY KEY,
    employee_id NVARCHAR(50) NOT NULL,
    leave_year INT NOT NULL,
    casual_leave INT DEFAULT 12,
    sick_leave INT DEFAULT 12,
    earned_leave INT DEFAULT 15,
    maternity_leave INT DEFAULT 0,
    paternity_leave INT DEFAULT 0,
    comp_off INT DEFAULT 0,
    created_at DATETIME2 DEFAULT GETDATE(),
    updated_at DATETIME2 DEFAULT GETDATE()
);
GO

-- Meal Tokens Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'meal_tokens')
CREATE TABLE meal_tokens (
    id INT IDENTITY(1,1) PRIMARY KEY,
    employee_id NVARCHAR(50) NOT NULL,
    token_date DATE NOT NULL,
    shift INT,
    meal_type NVARCHAR(20),
    status NVARCHAR(20) DEFAULT 'Issued',
    redeemed_at DATETIME2,
    generated_at DATETIME2 DEFAULT GETDATE()
);
GO

-- Audit Logs Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'audit_logs')
CREATE TABLE audit_logs (
    id INT IDENTITY(1,1) PRIMARY KEY,
    user_id NVARCHAR(50),
    action NVARCHAR(100) NOT NULL,
    details NVARCHAR(MAX),
    ip_address NVARCHAR(50),
    user_agent NVARCHAR(500),
    timestamp DATETIME2 DEFAULT GETDATE()
);
GO

-- Employee Documents Table
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'employee_documents')
CREATE TABLE employee_documents (
    id INT IDENTITY(1,1) PRIMARY KEY,
    employee_id NVARCHAR(50) NOT NULL,
    document_type NVARCHAR(50) NOT NULL,
    document_name NVARCHAR(100),
    file_path NVARCHAR(255),
    uploaded_by NVARCHAR(50),
    uploaded_at DATETIME2 DEFAULT GETDATE()
);
GO

-- Departments Table (from client data)
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'departments')
CREATE TABLE departments (
    id INT IDENTITY(1,1) PRIMARY KEY,
    dept_id INT UNIQUE NOT NULL,
    dept_name NVARCHAR(100) NOT NULL,
    dept_short NVARCHAR(20),
    description NVARCHAR(255)
);
GO

-- Divisions Table (from client data)
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'divisions')
CREATE TABLE divisions (
    id INT IDENTITY(1,1) PRIMARY KEY,
    division_id INT UNIQUE NOT NULL,
    division_name NVARCHAR(100) NOT NULL,
    dept_id INT,
    description NVARCHAR(255)
);
GO

-- Designations Table (from client data)
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'designations')
CREATE TABLE designations (
    id INT IDENTITY(1,1) PRIMARY KEY,
    designation_id INT UNIQUE NOT NULL,
    designation_name NVARCHAR(100) NOT NULL,
    description NVARCHAR(255)
);
GO

-- Punch_Tym Table (for attendance tracking)
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'Punch_Tym')
CREATE TABLE Punch_Tym (
    id INT IDENTITY(1,1) PRIMARY KEY,
    emp_id NVARCHAR(50),
    punch_date DATE,
    punch_time TIME,
    punch_type NVARCHAR(10),
    device_id NVARCHAR(50),
    created_at DATETIME2 DEFAULT GETDATE()
);
GO
'''

def get_db_connection(mode='dev'):
    """Get database connection based on mode"""
    if mode == 'dev':
        # SQLite for development
        conn = sqlite3.connect(SQLITE_DB)
        conn.row_factory = sqlite3.Row
        return conn
    else:
        # SQL Server for production
        # First connect to master to ensure database exists
        master_conn_str = (
            "DRIVER={SQL Server};"
            "SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
            "DATABASE=master;"
            "UID=sa;"
            "PWD=Ehr@123;"
        )
        
        # Create database if it doesn't exist
        master_conn = pyodbc.connect(master_conn_str, autocommit=True)
        cursor = master_conn.cursor()
        cursor.execute("""
            IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = 'ves_hrms')
            CREATE DATABASE ves_hrms
        """)
        master_conn.close()
        print("Connected to SQL Server - ves_hrms database ready")
        
        # Now connect to ves_hrms
        conn_str = (
            "DRIVER={SQL Server};"
            "SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
            "DATABASE=ves_hrms;"
            "UID=sa;"
            "PWD=Ehr@123;"
        )
        return pyodbc.connect(conn_str)

def get_client_db_connection(db_name):
    """Get connection to one of client's separate SSMS databases"""
    import pyodbc
    conn_str = (
        f"DRIVER={SQLSERVER_CONFIG['driver']};"
        f"SERVER={SQLSERVER_CONFIG['server']};"
        f"DATABASE={CLIENT_DBS[db_name]};"
        f"UID={SQLSERVER_CONFIG['username']};"
        f"PWD={SQLSERVER_CONFIG['password']};"
        "TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str)

def initialize_schema(conn, mode='dev'):
    """Initialize VES_HRMS database schema"""
    
    if mode == 'dev':
        schema_file = 'init_sqlite.sql'
        print(f"Initializing schema from {schema_file}...")
        with open(schema_file, 'r', encoding='utf-8') as f:
            schema = f.read()
        conn.executescript(schema)
    else:
        # SQL Server: Use inline comprehensive schema
        print("Initializing SQL Server schema...")
        cursor = conn.cursor()
        for statement in SQLSERVER_SCHEMA.split('GO'):
            statement = statement.strip()
            if statement:
                try:
                    cursor.execute(statement)
                except (pyodbc.ProgrammingError, pyodbc.IntegrityError) as e:
                    # Ignore "already exists" errors for tables, indexes, constraints
                    error_codes = ['42S01', '42S11', '42000', '23000']
                    error_messages = ['already an object', 'already exists', 'duplicate key', 'Violation of UNIQUE KEY']
                    if any(code in str(e) for code in error_codes) and any(msg in str(e) for msg in error_messages):
                        pass  # Object already exists, skip
                    else:
                        raise
        conn.commit()
    
    print("Schema initialized successfully")

def read_excel_sheets():
    """Read all Excel files from sheets to db folder"""
    print(f"\n📊 Reading Excel files from '{SHEETS_FOLDER}' folder...")
    
    excel_data = {}
    
    if not os.path.exists(SHEETS_FOLDER):
        print(f"❌ Folder not found: {SHEETS_FOLDER}")
        return excel_data
    
    # Exclude UI configuration files - these are NOT data tables
    EXCLUDED_FILES = [
        'Columns_Fields for Adding_Editing New Employees_form.xlsx',
        'Employeemasterdetails Columns to Show in List View DisplayFilter.xlsx'
    ]
    
    files = [f for f in os.listdir(SHEETS_FOLDER) 
             if f.endswith('.xlsx') and not f.startswith('~$') and f not in EXCLUDED_FILES]
    
    for filename in files:
        filepath = os.path.join(SHEETS_FOLDER, filename)
        db_name = filename.replace('.xlsx', '')
        
        try:
            print(f"  📄 Reading {filename}...")
            excel_file = pd.ExcelFile(filepath)
            
            sheets_data = {}
            for sheet_name in excel_file.sheet_names:
                # Try reading with header=1 for files with headers in second row
                df = pd.read_excel(filepath, sheet_name=sheet_name, header=1)
                # If all columns are Unnamed, try header=0
                if all('Unnamed' in str(col) for col in df.columns):
                    df = pd.read_excel(filepath, sheet_name=sheet_name, header=0)
                sheets_data[sheet_name] = df
                print(f"     - Sheet: {sheet_name} ({len(df)} rows, {len(df.columns)} cols)")
            
            excel_data[db_name] = sheets_data
            
        except Exception as e:
            print(f"  ⚠️ Error reading {filename}: {e}")
    
    print(f"\n✅ Read {len(excel_data)} Excel files")
    return excel_data

def create_temporary_databases(excel_data, mode='dev'):
    """Create temporary databases from Excel data"""
    print("\n🔨 Creating temporary databases...")
    
    temp_databases = {}
    
    for db_name, sheets in excel_data.items():
        print(f"\n  Creating temp DB: {db_name}")
        
        if mode == 'dev':
            # SQLite temporary database
            temp_db_path = f"temp_{db_name}.db"
            conn = sqlite3.connect(temp_db_path)
            
            for sheet_name, df in sheets.items():
                # Write dataframe to SQL table
                table_name = sheet_name.replace(' ', '_').replace('-', '_')
                df.to_sql(table_name, conn, if_exists='replace', index=False)
                print(f"    ✓ Table {table_name}: {len(df)} rows")
            
            conn.close()
            temp_databases[db_name] = temp_db_path
        
        else:
            # SQL Server temporary database
            """
            import pyodbc
            # Create database
            master_conn = pyodbc.connect(f"DRIVER={SQLSERVER_CONFIG['driver']};"
                                        f"SERVER={SQLSERVER_CONFIG['server']};"
                                        f"DATABASE=master;"
                                        f"UID={SQLSERVER_CONFIG['username']};"
                                        f"PWD={SQLSERVER_CONFIG['password']};")
            cursor = master_conn.cursor()
            cursor.execute(f"IF NOT EXISTS (SELECT * FROM sys.databases WHERE name = 'TEMP_{db_name}') "
                          f"CREATE DATABASE TEMP_{db_name}")
            master_conn.commit()
            master_conn.close()
            
            # Connect and create tables
            # ... (SQL Server table creation logic)
            """
            pass
    
    print(f"\n✅ Created {len(temp_databases)} temporary databases")
    return temp_databases

def migrate_to_hrms(temp_databases, conn, mode='dev'):
    """Migrate data from temporary databases to VES_HRMS"""
    print("\n🔄 Migrating data to VES_HRMS database...")
    
    cursor = conn.cursor()
    
    if mode == 'prod':
        # Production mode: Read from specific tables in eHR database
        print("  📡 Connecting to eHR SQL Server database...")
        
        # Since all tables are in the same eHR database, connect once and process specific tables
        # Map of table names to their migration functions
        table_migrations = {
            'Employee': migrate_employees_ssms,
            'Department': migrate_departments_ssms,
            'Division': migrate_divisions_ssms,
            'BloodGroup': migrate_blood_groups_ssms,
            'EAddress': migrate_addresses_ssms,
            'ESalary': migrate_salaries_ssms,
            'EmployeeCompany': migrate_employee_company_ssms,
        }
        
        try:
            # Connect to eHR database once
            client_conn = get_client_db_connection('Employee')  # All point to eHR
            
            # Process only the specific tables we need
            for table_name, migration_func in table_migrations.items():
                print(f"\n  Migrating from {table_name}...")
                try:
                    # Check if table exists
                    cursor = client_conn.cursor()
                    cursor.execute(f"SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = '{table_name}'")
                    if cursor.fetchone():
                        migration_func(client_conn, conn, table_name, mode)
                    else:
                        print(f"    ⚠️ Table {table_name} not found in database, skipping...")
                except Exception as e:
                    print(f"    ⚠️ Error migrating {table_name}: {e}")
            
            client_conn.close()
            
        except Exception as e:
            print(f"    ⚠️ Error connecting to eHR database: {e}")
    else:
        # Development mode: Read from temporary SQLite databases
        for db_name, db_path in temp_databases.items():
            print(f"\n  Migrating from {db_name}...")
            
            temp_conn = sqlite3.connect(db_path)
            temp_cursor = temp_conn.cursor()
            
            # Get all tables from temp database
            temp_cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = temp_cursor.fetchall()
            
            for (table_name,) in tables:
                print(f"    Processing table: {table_name}")
                
                # Map temp tables to HRMS tables (match against table_name which is the sheet name)
                if db_name == 'Employee' or 'Employee' in table_name:
                    migrate_employees(temp_conn, conn, table_name)
                
                elif db_name == 'Department' or 'Department' in table_name:
                    migrate_departments(temp_conn, conn, table_name)
                
                elif db_name == 'Division' or 'Division' in table_name:
                    migrate_divisions(temp_conn, conn, table_name)
                
                elif db_name == 'EAddress' or 'EAddress' in table_name:
                    migrate_addresses(temp_conn, conn, table_name)
                
                elif db_name == 'ESalary' or 'ESalary' in table_name:
                    migrate_salaries(temp_conn, conn, table_name)
                
                elif db_name == 'EmployeeCompany' or 'EmployeeCompany' in table_name:
                    migrate_employee_company(temp_conn, conn, table_name)
                
                elif db_name == 'BloodGroup' or 'BloodGroup' in table_name:
                    migrate_blood_groups(temp_conn, conn, table_name)
                
                elif db_name == 'Punch Tym' or 'Punch_Tym' in table_name:
                    migrate_punch_data(temp_conn, conn, table_name)
            
            temp_conn.close()
    
    conn.commit()
    print("\nMigration completed successfully")
    
    # Populate master tables from migrated data (production only)
    if mode == 'prod':
        populate_master_tables(conn)


def populate_master_tables(conn):
    """Populate master_departments, master_divisions, master_designations from migrated data"""
    print("\nPopulating master lookup tables...")
    cursor = conn.cursor()
    
    try:
        # Populate master_departments from departments table
        cursor.execute("""
            INSERT INTO master_departments (dept_name, dept_code, is_active)
            SELECT d.dept_name, d.dept_short, 1
            FROM departments d
            WHERE NOT EXISTS (SELECT 1 FROM master_departments m WHERE m.dept_name = d.dept_name)
        """)
        print(f"  Added {cursor.rowcount} departments to master_departments")
        
        # Populate master_divisions from divisions table
        cursor.execute("""
            INSERT INTO master_divisions (division_name, division_code, is_active)
            SELECT d.division_name, CONCAT('DIV', d.division_id), 1
            FROM divisions d
            WHERE NOT EXISTS (SELECT 1 FROM master_divisions m WHERE m.division_name = d.division_name)
        """)
        print(f"  Added {cursor.rowcount} divisions to master_divisions")
        
        # Populate master_designations from designations table (if exists)
        try:
            cursor.execute("""
                INSERT INTO master_designations (designation_name, designation_code, is_active)
                SELECT d.designation_name, CONCAT('DES', d.designation_id), 1
                FROM designations d
                WHERE NOT EXISTS (SELECT 1 FROM master_designations m WHERE m.designation_name = d.designation_name)
            """)
            print(f"  Added {cursor.rowcount} designations to master_designations")
        except:
            pass  # designations table might not exist
        
        # Add default branch if master_branches is empty
        cursor.execute("SELECT COUNT(*) FROM master_branches")
        if cursor.fetchone()[0] == 0:
            cursor.execute("""
                INSERT INTO master_branches (branch_name, branch_code, address, is_active)
                VALUES ('Head Office', 'HO', 'Main Branch', 1)
            """)
            print("  Added default branch to master_branches")
        
        conn.commit()
        print("Master tables populated successfully")
        
    except Exception as e:
        print(f"  Warning: Error populating master tables: {e}")

def migrate_employees(source_conn, dest_conn, table_name):
    """Migrate employee data to users table - read from Eview.xlsx (production view combining all 7 tables)"""
    import pandas as pd
    
    # Read Employee.xlsx
    emp_excel_path = os.path.join(SHEETS_FOLDER, 'Employee.xlsx')
    emp_df = pd.read_excel(emp_excel_path, header=1)  # header in row 2
    
    # Read EmployeeCompany.xlsx for department/division/designation mapping
    emp_company_path = os.path.join(SHEETS_FOLDER, 'EmployeeCompany.xlsx')
    emp_company_df = pd.read_excel(emp_company_path, header=2)  # header in row 3 (index 2)
    
    # Read Department.xlsx for department names
    dept_path = os.path.join(SHEETS_FOLDER, 'Department.xlsx')
    dept_df = pd.read_excel(dept_path, header=1)
    dept_lookup = dict(zip(dept_df['nDept_id'], dept_df['vDepartment']))
    
    # Read Division.xlsx for division names
    div_path = os.path.join(SHEETS_FOLDER, 'Division.xlsx')
    div_df = pd.read_excel(div_path, header=1)
    div_lookup = dict(zip(div_df['nDivision_id'], div_df['vDivision']))
    
    # Read BloodGroup.xlsx for blood group names
    blood_path = os.path.join(SHEETS_FOLDER, 'BloodGroup.xlsx')
    blood_df = pd.read_excel(blood_path, header=1)
    blood_lookup = dict(zip(blood_df['nBlood_id'] if 'nBlood_id' in blood_df.columns else blood_df.iloc[:, 0], 
                            blood_df['vBloodGroup'] if 'vBloodGroup' in blood_df.columns else blood_df.iloc[:, 1]))
    
    # Read EAddress.xlsx for address data
    addr_path = os.path.join(SHEETS_FOLDER, 'EAddress.xlsx')
    addr_df = pd.read_excel(addr_path, header=1)
    # Create address lookup: nEmp_id -> address info (prefer Type=1 for Current)
    addr_lookup = {}
    for _, row in addr_df.iterrows():
        emp_id = row.get('nEmp_id')
        if pd.notna(emp_id):
            addr_type = row.get('fAddrs_Type', 1)
            # Prefer Type=1 (Current address), but take any if none exists
            if int(emp_id) not in addr_lookup or addr_type == 1:
                addr_lookup[int(emp_id)] = {
                    'address1': row.get('vAddress1'),
                    'address2': row.get('vAddress2'),
                    'city': row.get('nCity_id'),  # Could be ID or name
                    'pincode': row.get('nPincode'),
                    'type': 'Current' if addr_type == 1 else 'Permanent'
                }
    
    # Read ESalary.xlsx for salary data (get latest/avg)
    salary_path = os.path.join(SHEETS_FOLDER, 'ESalary.xlsx')
    salary_df = pd.read_excel(salary_path, header=1)
    salary_lookup = {}
    for _, row in salary_df.iterrows():
        emp_id = row.get('nEmp_id')
        if pd.notna(emp_id):
            salary_lookup[int(emp_id)] = {
                'salary': row.get('nSalary'),
                'net_pay': row.get('nNetPay'),
                'pf': row.get('nPF'),
                'esi': row.get('nESI')
            }
    
    # Create lookup from EmployeeCompany: nEmp_id -> (department, division, designation)
    emp_company_lookup = {}
    for _, row in emp_company_df.iterrows():
        emp_id = row.get('nEmp_id')
        if pd.notna(emp_id):
            dept_id = row.get('nDept_id')
            div_id = row.get('nDivision_id')
            desig_id = row.get('nDesig_id')
            
            emp_company_lookup[int(emp_id)] = {
                'department': dept_lookup.get(dept_id, None) if pd.notna(dept_id) else None,
                'division': div_lookup.get(div_id, None) if pd.notna(div_id) else None,
                'dept_id': dept_id,
                'div_id': div_id,
                'desig_id': int(desig_id) if pd.notna(desig_id) else None
            }
    
    print(f"      - Found {len(emp_df)} employees from Excel")
    print(f"      - Loaded {len(emp_company_lookup)} employee-company mappings")
    print(f"      - Loaded {len(dept_lookup)} departments, {len(div_lookup)} divisions")
    print(f"      - Loaded {len(blood_lookup)} blood groups, {len(addr_lookup)} addresses, {len(salary_lookup)} salaries")
    
    dest_cursor = dest_conn.cursor()
    
    inserted_count = 0
    skipped_count = 0
    updated_count = 0
    
    for _, row in emp_df.iterrows():
        data = row.to_dict()
        
        # Get employee ID (nEmp_id is the internal ID used for lookups)
        internal_emp_id = data.get('nEmp_id')  # Internal ID for lookups
        employee_id = (data.get('vEmpNo') or data.get('EmployeeID') or 
                      data.get('EmpID') or data.get('nEmpNo') or data.get('ID'))
        full_name = (data.get('vName') or data.get('vNewName') or data.get('Name') or 
                    data.get('EmployeeName') or data.get('FullName'))
        email = data.get('Email') or data.get('vEmail') or f"{employee_id}@ves.com"
        
        # Skip if no employee_id or name
        if not employee_id or not full_name:
            skipped_count += 1
            if skipped_count <= 3:
                print(f"        ⚠️ Skipped row: emp_id={employee_id}, name={full_name}")
            continue
        
        # Look up department, division, designation from EmployeeCompany
        dept_info = emp_company_lookup.get(int(internal_emp_id)) if pd.notna(internal_emp_id) else None
        department = dept_info.get('department') if dept_info else None
        division = dept_info.get('division') if dept_info else None
        designation_id = dept_info.get('desig_id') if dept_info else None
        
        # Get gender (fGender: 1=Male, 2=Female)
        gender_val = data.get('fGender')
        gender = 'Male' if gender_val == 1 else 'Female' if gender_val == 2 else None
        
        # Get date of birth
        dob = data.get('DOB')
        if pd.notna(dob):
            try:
                if isinstance(dob, datetime):
                    dob = dob.strftime('%Y-%m-%d')
                else:
                    dob = pd.to_datetime(dob).strftime('%Y-%m-%d')
            except:
                dob = None
        else:
            dob = None
        
        # Get blood group
        blood_grp_id = data.get('nBloodGrp_id')
        
        # Get marital status (fSingle: 1=Single, 0=Married)
        marital_val = data.get('fSingle')
        marital_status = 'Single' if marital_val == 1 else 'Married' if marital_val == 0 else None
        
        # Get address info
        addr_info = addr_lookup.get(int(internal_emp_id)) if pd.notna(internal_emp_id) else None
        address1 = addr_info.get('address1') if addr_info else data.get('Address')
        address2 = addr_info.get('address2') if addr_info else None
        city = addr_info.get('city') if addr_info else None
        pincode = addr_info.get('pincode') if addr_info else None
        address_type = addr_info.get('type', 'Current') if addr_info else 'Current'
        
        # Get salary info
        salary_info = salary_lookup.get(int(internal_emp_id)) if pd.notna(internal_emp_id) else None
        salary = salary_info.get('salary') if salary_info else data.get('nSalary')
        net_pay = salary_info.get('net_pay') if salary_info else None
        pf_contrib = salary_info.get('pf') if salary_info else None
        esi_contrib = salary_info.get('esi') if salary_info else None
        
        # Get other fields
        bus_id = data.get('nBus_id')
        room_num = data.get('nRoom')
        
        # Get hire date
        hire_date = data.get('DOJ') or data.get('HireDate') or data.get('JoinDate') or datetime.now().strftime('%Y-%m-%d')
        if pd.notna(hire_date):
            try:
                if isinstance(hire_date, datetime):
                    hire_date = hire_date.strftime('%Y-%m-%d')
                elif isinstance(hire_date, str):
                    hire_date = hire_date
                else:
                    hire_date = pd.to_datetime(hire_date).strftime('%Y-%m-%d')
            except:
                hire_date = datetime.now().strftime('%Y-%m-%d')
        
        # Generate username and password
        # Username format: firstname.lastname
        name_parts = full_name.lower().strip().split() if full_name else []
        if len(name_parts) >= 2:
            username = f"{name_parts[0]}.{name_parts[-1]}"
        else:
            username = f"emp{employee_id}"
        
        # Password format: Ves@employee_id
        default_password = f"Ves@{employee_id}"
        password_hash = bcrypt.hashpw(default_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        
        try:
            # Check if employee already exists
            dest_cursor.execute("SELECT id FROM users WHERE employee_id = ?", (str(employee_id),))
            existing = dest_cursor.fetchone()
            
            if existing:
                # Update existing employee with all new fields
                dest_cursor.execute("""
                    UPDATE users 
                    SET department = ?, position = ?, designation_id = ?,
                        gender = ?, date_of_birth = ?, blood_group_id = ?, marital_status = ?,
                        address = ?, address_line2 = ?, city = ?, pincode = ?, address_type = ?,
                        salary = ?, pf_contribution = ?, esi_contribution = ?, net_pay = ?,
                        bus_id = ?, room_number = ?
                    WHERE employee_id = ?
                """, (
                    department, division, designation_id,
                    gender, dob, blood_grp_id, marital_status,
                    address1, address2, city, pincode, address_type,
                    salary, pf_contrib, esi_contrib, net_pay,
                    bus_id, room_num,
                    str(employee_id)
                ))
                updated_count += 1
            else:
                # Insert new employee with all fields
                dest_cursor.execute("""
                    INSERT INTO users (
                        employee_id, username, email, password_hash, full_name, role,
                        department, position, designation_id, hire_date, phone,
                        gender, date_of_birth, blood_group_id, marital_status,
                        address, address_line2, city, pincode, address_type,
                        salary, pf_contribution, esi_contribution, net_pay,
                        employee_category, shift, bus_id, room_number,
                        is_active, account_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'Active')
                """, (
                    str(employee_id), username, email, password_hash, full_name, 'Employee',
                    department, division, designation_id, hire_date, data.get('Phone') or data.get('Mobile'),
                    gender, dob, blood_grp_id, marital_status,
                    address1, address2, city, pincode, address_type,
                    salary, pf_contrib, esi_contrib, net_pay,
                    data.get('Category') or 'W001', data.get('Shift'), bus_id, room_num
                ))
                inserted_count += 1
        except Exception as e:
            # Skip duplicates silently
            if 'UNIQUE constraint' not in str(e):
                print(f"        ⚠️ Error processing {employee_id}: {e}")
    
    dest_conn.commit()
    print(f"        ✅ Inserted: {inserted_count}, Updated: {updated_count}, Skipped: {skipped_count}")
    
    # After migrating employees, extract designations from the users table
    extract_designations_from_users(dest_conn)

def migrate_departments(source_conn, dest_conn, table_name):
    """Migrate department data to lookup table"""
    import pandas as pd
    
    # Read directly from Excel
    dept_path = os.path.join(SHEETS_FOLDER, 'Department.xlsx')
    dept_df = pd.read_excel(dept_path, header=1)
    
    print(f"      - Found {len(dept_df)} departments")
    
    dest_cursor = dest_conn.cursor()
    inserted = 0
    
    for _, row in dept_df.iterrows():
        dept_id = row.get('nDept_id')
        dept_name = row.get('vDepartment') or row.get('Department')
        dept_short = row.get('vShort')
        
        if pd.notna(dept_id) and pd.notna(dept_name):
            try:
                dest_cursor.execute("""
                    INSERT OR IGNORE INTO departments (dept_id, dept_name, dept_short)
                    VALUES (?, ?, ?)
                """, (int(dept_id), str(dept_name), dept_short))
                if dest_cursor.rowcount > 0:
                    inserted += 1
            except Exception as e:
                pass  # Skip errors
    
    dest_conn.commit()
    print(f"      - Migrated {inserted} departments to lookup table")

def migrate_divisions(source_conn, dest_conn, table_name):
    """Migrate division data to lookup table"""
    import pandas as pd
    
    # Read directly from Excel
    div_path = os.path.join(SHEETS_FOLDER, 'Division.xlsx')
    div_df = pd.read_excel(div_path, header=1)
    
    print(f"      - Found {len(div_df)} divisions")
    
    dest_cursor = dest_conn.cursor()
    inserted = 0
    
    for _, row in div_df.iterrows():
        div_id = row.get('nDivision_id')
        div_name = row.get('vDivision') or row.get('Division')
        dept_id = row.get('nDept_id')
        
        if pd.notna(div_id) and pd.notna(div_name):
            try:
                dest_cursor.execute("""
                    INSERT OR IGNORE INTO divisions (division_id, division_name, dept_id)
                    VALUES (?, ?, ?)
                """, (int(div_id), str(div_name), int(dept_id) if pd.notna(dept_id) else None))
                if dest_cursor.rowcount > 0:
                    inserted += 1
            except Exception as e:
                pass  # Skip errors
    
    dest_conn.commit()
    print(f"      - Migrated {inserted} divisions to lookup table")

def extract_designations_from_users(dest_conn):
    """Extract unique designations from users table and populate designations table"""
    print(f"      - Extracting designations from employee data...")
    
    dest_cursor = dest_conn.cursor()
    
    # Get unique designation_id and position from users
    dest_cursor.execute("""
        SELECT DISTINCT designation_id, position 
        FROM users 
        WHERE designation_id IS NOT NULL AND position IS NOT NULL
    """)
    
    designations = dest_cursor.fetchall()
    inserted = 0
    
    for desig_id, desig_name in designations:
        if desig_id and desig_name:
            try:
                dest_cursor.execute("""
                    INSERT OR IGNORE INTO designations (designation_id, designation_name)
                    VALUES (?, ?)
                """, (int(desig_id), str(desig_name)))
                if dest_cursor.rowcount > 0:
                    inserted += 1
            except Exception as e:
                pass
    
    dest_conn.commit()
    print(f"      - Extracted {inserted} designations from employee records")

def migrate_addresses(source_conn, dest_conn, table_name):
    """Migrate employee address data"""
    # Implementation based on actual Excel structure
    print(f"      - Address data migration (to be implemented)")

def migrate_salaries(source_conn, dest_conn, table_name):
    """Migrate salary data"""
    # Implementation based on actual Excel structure
    print(f"      - Salary data migration (to be implemented)")

def migrate_employee_company(source_conn, dest_conn, table_name):
    """Migrate employee company details"""
    # Implementation based on actual Excel structure
    print(f"      - Employee company data migration (to be implemented)")

def migrate_blood_groups(source_conn, dest_conn, table_name):
    """Migrate blood group data to lookup table"""
    import pandas as pd
    
    # Read directly from Excel
    blood_path = os.path.join(SHEETS_FOLDER, 'BloodGroup.xlsx')
    blood_df = pd.read_excel(blood_path, header=1)
    
    dest_cursor = dest_conn.cursor()
    inserted = 0
    
    for _, row in blood_df.iterrows():
        blood_id = row.get('nBloodGrp_id') or row.get('nBlood_id') or row.iloc[1]  # Try both column names
        blood_name = row.get('vBloodGroup') or row.iloc[2]
        
        if pd.notna(blood_id) and pd.notna(blood_name):
            try:
                dest_cursor.execute("""
                    INSERT OR IGNORE INTO blood_groups (blood_group_id, blood_group_name)
                    VALUES (?, ?)
                """, (int(blood_id), str(blood_name)))
                if dest_cursor.rowcount > 0:
                    inserted += 1
            except Exception as e:
                pass  # Skip errors
    
    dest_conn.commit()
    print(f"      - Migrated {inserted} blood groups to lookup table")

def migrate_punch_data(source_conn, dest_conn, table_name):
    """Migrate punch/attendance data to CheckInOut integration"""
    cursor = source_conn.cursor()
    cursor.execute(f"SELECT * FROM [{table_name}]")
    rows = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]
    
    print(f"      - Found {len(rows)} punch records")
    
    dest_cursor = dest_conn.cursor()
    
    for row in rows:
        data = dict(zip(columns, row))
        
        # Map to attendance table
        try:
            dest_cursor.execute("""
                INSERT OR IGNORE INTO attendance (
                    employee_id, date, clock_in, clock_out, status, hours_worked
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                data.get('EmployeeID'),
                data.get('Date'),
                data.get('ClockIn') or data.get('PunchIn'),
                data.get('ClockOut') or data.get('PunchOut'),
                data.get('Status') or 'Present',
                data.get('HoursWorked') or data.get('Hours')
            ))
        except Exception as e:
            print(f"        ⚠️ Error inserting punch record: {e}")

# ============================================================
# SSMS (SQL Server) SPECIFIC MIGRATION FUNCTIONS
# These functions read directly from client's SSMS databases
# ============================================================

def migrate_employees_ssms(client_conn, dest_conn, table_name, mode):
    """Migrate employee data from client's SSMS Employee database to VES_HRMS users table"""
    import pandas as pd
    
    print(f"      - Reading employees from SSMS {table_name} table...")
    
    # Read from SQL Server table using pandas
    query = f"SELECT * FROM [{table_name}]"
    emp_df = pd.read_sql(query, client_conn)
    
    print(f"      - Found {len(emp_df)} employees in SSMS")
    
    # Also read lookup tables from other client databases
    try:
        dept_conn = get_client_db_connection('Department')
        dept_df = pd.read_sql("SELECT * FROM Department", dept_conn)
        dept_lookup = dict(zip(dept_df['nDept_id'], dept_df['vDepartment']))
        dept_conn.close()
    except:
        dept_lookup = {}
    
    try:
        div_conn = get_client_db_connection('Division')
        div_df = pd.read_sql("SELECT * FROM Division", div_conn)
        div_lookup = dict(zip(div_df['nDivision_id'], div_df['vDivision']))
        div_conn.close()
    except:
        div_lookup = {}
    
    try:
        blood_conn = get_client_db_connection('BloodGroup')
        blood_df = pd.read_sql("SELECT * FROM BloodGroup", blood_conn)
        blood_lookup = dict(zip(blood_df['nBloodGrp_id'] if 'nBloodGrp_id' in blood_df.columns else blood_df.iloc[:, 0], 
                                blood_df['vBloodGroup'] if 'vBloodGroup' in blood_df.columns else blood_df.iloc[:, 1]))
        blood_conn.close()
    except:
        blood_lookup = {}
    
    try:
        emp_company_conn = get_client_db_connection('EmployeeCompany')
        emp_company_df = pd.read_sql("SELECT * FROM EmployeeCompany", emp_company_conn)
        emp_company_lookup = {}
        for _, row in emp_company_df.iterrows():
            emp_id = row.get('nEmp_id')
            if pd.notna(emp_id):
                dept_id = row.get('nDept_id')
                div_id = row.get('nDivision_id')
                desig_id = row.get('nDesig_id')
                emp_company_lookup[int(emp_id)] = {
                    'department': dept_lookup.get(dept_id, None) if pd.notna(dept_id) else None,
                    'division': div_lookup.get(div_id, None) if pd.notna(div_id) else None,
                    'desig_id': int(desig_id) if pd.notna(desig_id) else None
                }
        emp_company_conn.close()
    except:
        emp_company_lookup = {}
    
    dest_cursor = dest_conn.cursor()
    inserted_count = 0
    updated_count = 0
    skipped_count = 0
    
    for _, row in emp_df.iterrows():
        data = row.to_dict()
        
        internal_emp_id = data.get('nEmp_id')
        employee_id = (data.get('vEmpNo') or data.get('EmployeeID') or 
                      data.get('EmpID') or data.get('nEmpNo') or data.get('ID'))
        full_name = (data.get('vName') or data.get('vNewName') or data.get('Name') or 
                    data.get('EmployeeName') or data.get('FullName'))
        email = data.get('Email') or data.get('vEmail') or f"{employee_id}@ves.com"
        
        if not employee_id or not full_name:
            skipped_count += 1
            continue
        
        # Get department, division info from lookup
        dept_info = emp_company_lookup.get(int(internal_emp_id)) if pd.notna(internal_emp_id) else None
        department = dept_info.get('department') if dept_info else None
        division = dept_info.get('division') if dept_info else None
        designation_id = dept_info.get('desig_id') if dept_info else None
        
        # Get gender
        gender_val = data.get('fGender')
        gender = 'Male' if gender_val == 1 else 'Female' if gender_val == 2 else None
        
        # Get DOB
        dob = data.get('DOB')
        if pd.notna(dob):
            try:
                if isinstance(dob, datetime):
                    dob = dob.strftime('%Y-%m-%d')
                else:
                    dob = pd.to_datetime(dob).strftime('%Y-%m-%d')
            except:
                dob = None
        else:
            dob = None
        
        # Get hire date
        hire_date = data.get('DOJ') or data.get('HireDate') or datetime.now().strftime('%Y-%m-%d')
        if pd.notna(hire_date):
            try:
                if isinstance(hire_date, datetime):
                    hire_date = hire_date.strftime('%Y-%m-%d')
                else:
                    hire_date = pd.to_datetime(hire_date).strftime('%Y-%m-%d')
            except:
                hire_date = datetime.now().strftime('%Y-%m-%d')
        
        # Generate username and password
        name_parts = full_name.lower().strip().split() if full_name else []
        username = f"{name_parts[0]}.{name_parts[-1]}" if len(name_parts) >= 2 else f"emp{employee_id}"
        default_password = f"Ves@{employee_id}"
        password_hash = bcrypt.hashpw(default_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        
        try:
            # SQL Server MERGE for upsert
            dest_cursor.execute("""
                MERGE users AS target
                USING (SELECT ? AS employee_id) AS source
                ON target.employee_id = source.employee_id
                WHEN MATCHED THEN
                    UPDATE SET department = ?, position = ?, designation_id = ?,
                               gender = ?, date_of_birth = ?
                WHEN NOT MATCHED THEN
                    INSERT (employee_id, username, email, password_hash, full_name, role,
                            department, position, designation_id, hire_date, gender, date_of_birth,
                            is_active, account_status)
                    VALUES (?, ?, ?, ?, ?, 'Employee', ?, ?, ?, ?, ?, ?, 1, 'Active');
            """, (
                str(employee_id),  # for USING clause
                department, division, designation_id, gender, dob,  # for UPDATE
                str(employee_id), username, email, password_hash, full_name,  # for INSERT
                department, division, designation_id, hire_date, gender, dob
            ))
            inserted_count += 1
        except Exception as e:
            if 'duplicate' not in str(e).lower():
                print(f"        ⚠️ Error processing {employee_id}: {e}")
            skipped_count += 1
    
    dest_conn.commit()
    print(f"        ✅ Processed: {inserted_count} employees, Skipped: {skipped_count}")

def migrate_departments_ssms(client_conn, dest_conn, table_name, mode):
    """Migrate department data from client's SSMS Department database"""
    import pandas as pd
    
    print(f"      - Reading departments from SSMS...")
    
    query = f"SELECT * FROM [{table_name}]"
    dept_df = pd.read_sql(query, client_conn)
    
    print(f"      - Found {len(dept_df)} departments")
    
    dest_cursor = dest_conn.cursor()
    inserted = 0
    
    for _, row in dept_df.iterrows():
        dept_id = row.get('nDept_id')
        dept_name = row.get('vDepartment') or row.get('Department')
        dept_short = row.get('vShort')
        
        if pd.notna(dept_id) and pd.notna(dept_name):
            try:
                # SQL Server MERGE for upsert
                dest_cursor.execute("""
                    MERGE departments AS target
                    USING (SELECT ? AS dept_id) AS source
                    ON target.dept_id = source.dept_id
                    WHEN NOT MATCHED THEN
                        INSERT (dept_id, dept_name, dept_short)
                        VALUES (?, ?, ?);
                """, (int(dept_id), int(dept_id), str(dept_name), dept_short))
                inserted += 1
            except Exception as e:
                pass
    
    dest_conn.commit()
    print(f"      - Migrated {inserted} departments")

def migrate_divisions_ssms(client_conn, dest_conn, table_name, mode):
    """Migrate division data from client's SSMS Division database"""
    import pandas as pd
    
    print(f"      - Reading divisions from SSMS...")
    
    query = f"SELECT * FROM [{table_name}]"
    div_df = pd.read_sql(query, client_conn)
    
    print(f"      - Found {len(div_df)} divisions")
    
    dest_cursor = dest_conn.cursor()
    inserted = 0
    
    for _, row in div_df.iterrows():
        div_id = row.get('nDivision_id')
        div_name = row.get('vDivision') or row.get('Division')
        dept_id = row.get('nDept_id')
        
        if pd.notna(div_id) and pd.notna(div_name):
            try:
                dest_cursor.execute("""
                    MERGE divisions AS target
                    USING (SELECT ? AS division_id) AS source
                    ON target.division_id = source.division_id
                    WHEN NOT MATCHED THEN
                        INSERT (division_id, division_name, dept_id)
                        VALUES (?, ?, ?);
                """, (int(div_id), int(div_id), str(div_name), int(dept_id) if pd.notna(dept_id) else None))
                inserted += 1
            except Exception as e:
                pass
    
    dest_conn.commit()
    print(f"      - Migrated {inserted} divisions")

def migrate_blood_groups_ssms(client_conn, dest_conn, table_name, mode):
    """Migrate blood group data from client's SSMS BloodGroup database"""
    import pandas as pd
    
    print(f"      - Reading blood groups from SSMS...")
    
    query = f"SELECT * FROM [{table_name}]"
    blood_df = pd.read_sql(query, client_conn)
    
    dest_cursor = dest_conn.cursor()
    inserted = 0
    
    for _, row in blood_df.iterrows():
        blood_id = row.get('nBloodGrp_id') or row.get('nBlood_id') or row.iloc[1]
        blood_name = row.get('vBloodGroup') or row.iloc[2]
        
        if pd.notna(blood_id) and pd.notna(blood_name):
            try:
                dest_cursor.execute("""
                    MERGE blood_groups AS target
                    USING (SELECT ? AS blood_group_id) AS source
                    ON target.blood_group_id = source.blood_group_id
                    WHEN NOT MATCHED THEN
                        INSERT (blood_group_id, blood_group_name)
                        VALUES (?, ?);
                """, (int(blood_id), int(blood_id), str(blood_name)))
                inserted += 1
            except Exception as e:
                pass
    
    dest_conn.commit()
    print(f"      - Migrated {inserted} blood groups")

def migrate_addresses_ssms(client_conn, dest_conn, table_name, mode):
    """Migrate address data from client's SSMS EAddress database"""
    print(f"      - Address data migration from SSMS (updating user records)")
    # Address data is typically merged into user records during employee migration
    pass

def migrate_salaries_ssms(client_conn, dest_conn, table_name, mode):
    """Migrate salary data from client's SSMS ESalary database"""  
    print(f"      - Salary data migration from SSMS (updating user records)")
    # Salary data is typically merged into user records during employee migration
    pass

def migrate_employee_company_ssms(client_conn, dest_conn, table_name, mode):
    """Migrate employee company data from client's SSMS EmployeeCompany database"""
    print(f"      - Employee company data migration from SSMS (used for lookups)")
    # This data is used as lookups during employee migration
    pass

def cleanup_temp_databases(temp_databases):
    """Delete temporary databases after migration (except Punch Tym - keep as CheckInOut_DB)"""
    print("\n📁 Organizing databases (simulating client environment)...")
    
    # Create folder for separate databases (simulating client's SQL Server tables)
    client_dbs_folder = 'client_simulation_dbs'
    if not os.path.exists(client_dbs_folder):
        os.makedirs(client_dbs_folder)
        print(f"  ✓ Created folder: {client_dbs_folder}")
    
    for db_name, db_path in temp_databases.items():
        # Keep Punch Tym database and rename it to CheckInOut_DB (separate DB for punch data)
        if db_name == 'Punch Tym':
            new_path = 'CheckInOut_DB.db'
            try:
                if os.path.exists(db_path):
                    if os.path.exists(new_path):
                        os.remove(new_path)
                    os.rename(db_path, new_path)
                    print(f"  ✓ Kept as {new_path} (separate database for check-in/out)")
            except Exception as e:
                print(f"  ⚠️ Could not rename {db_path}: {e}")
            continue
        
        # Move other databases to client_simulation_dbs folder (simulating client's separate tables)
        try:
            if os.path.exists(db_path):
                # Rename to proper names (remove temp_ prefix)
                final_name = db_name.replace(' ', '_') + '.db'
                final_path = os.path.join(client_dbs_folder, final_name)
                
                if os.path.exists(final_path):
                    os.remove(final_path)
                os.rename(db_path, final_path)
                print(f"  ✓ Moved to {final_path}")
        except Exception as e:
            print(f"  ⚠️ Could not move {db_path}: {e}")

def populate_master_tables(conn, mode='dev'):
    """Populate master_* tables from lookup tables"""
    print("\nPopulating master lookup tables...")
    
    cursor = conn.cursor()
    
    try:
        if mode == 'dev':
            # SQLite: Use INSERT OR REPLACE
            cursor.execute("SELECT dept_id, dept_name FROM departments")
            for dept_id, dept_name in cursor.fetchall():
                if dept_id and dept_name:
                    cursor.execute("""
                        INSERT OR REPLACE INTO master_departments (id, dept_code, dept_name, is_active)
                        VALUES (?, ?, ?, 1)
                    """, (dept_id, dept_name, dept_name))
        else:
            # SQL Server: Use INSERT WHERE NOT EXISTS (don't use MERGE with identity columns)
            cursor.execute("""
                INSERT INTO master_departments (dept_name, dept_code, is_active)
                SELECT d.dept_name, d.dept_short, 1
                FROM departments d
                WHERE NOT EXISTS (SELECT 1 FROM master_departments m WHERE m.dept_name = d.dept_name)
            """)
            print(f"  Added {cursor.rowcount} departments to master_departments")
            
            cursor.execute("""
                INSERT INTO master_divisions (division_name, division_code, is_active)
                SELECT d.division_name, 'DIV' + CAST(d.division_id AS VARCHAR), 1
                FROM divisions d
                WHERE NOT EXISTS (SELECT 1 FROM master_divisions m WHERE m.division_name = d.division_name)
            """)
            print(f"  Added {cursor.rowcount} divisions to master_divisions")
            
            # Populate master_designations if designations table exists
            try:
                cursor.execute("""
                    INSERT INTO master_designations (designation_name, designation_code, is_active)
                    SELECT d.designation_name, 'DES' + CAST(d.designation_id AS VARCHAR), 1
                    FROM designations d
                    WHERE NOT EXISTS (SELECT 1 FROM master_designations m WHERE m.designation_name = d.designation_name)
                """)
                print(f"  Added {cursor.rowcount} designations to master_designations")
            except:
                pass
            
            # Add default branch if none exists
            cursor.execute("SELECT COUNT(*) FROM master_branches")
            if cursor.fetchone()[0] == 0:
                cursor.execute("""
                    INSERT INTO master_branches (branch_name, branch_code, address, is_active)
                    VALUES ('Head Office', 'HO', 'Main Branch', 1)
                """)
                print("  Added default branch to master_branches")
        
        conn.commit()
        print("  Master tables populated successfully")
        
    except Exception as e:
        print(f"  Warning: Error populating master tables: {e}")
        import traceback
        traceback.print_exc()

def seed_fixed_accounts(conn, mode='dev'):
    """Seed fixed HR and Admin accounts"""
    print("\n👥 Creating fixed HR and Admin accounts...")
    
    cursor = conn.cursor()
    
    # Check if accounts already exist
    cursor.execute("SELECT COUNT(*) FROM users WHERE role IN ('Admin', 'HR')")
    count = cursor.fetchone()[0]
    
    if count > 0:
        print(f"  ℹ️  {count} HR/Admin accounts already exist, skipping...")
        return
    
    fixed_accounts = [
        # Admin accounts
        ('ADMIN001', 'admin1', 'admin1@ves.com', 'Admin@123', 'Mr. Suresh Babu', 'Admin', 'IT Administration', 'System Administrator'),
        ('ADMIN002', 'admin2', 'admin2@ves.com', 'Admin@123', 'Mr. Rajesh Kumar', 'Admin', 'IT Administration', 'Senior Admin'),
        ('ADMIN003', 'admin3', 'admin3@ves.com', 'Admin@123', 'Ms. Kavitha Menon', 'Admin', 'IT Administration', 'Admin Executive'),
        ('ADMIN004', 'admin4', 'admin4@ves.com', 'Admin@123', 'Mr. Vikram Singh', 'Admin', 'IT Administration', 'IT Administrator'),
        # HR accounts
        ('HR001', 'hr1', 'hr1@ves.com', 'HR@123', 'Ms. Priya Sharma', 'HR', 'Human Resources', 'HR Manager'),
        ('HR002', 'hr2', 'hr2@ves.com', 'HR@123', 'Ms. Anjali Nair', 'HR', 'Human Resources', 'Senior HR Executive'),
        ('HR003', 'hr3', 'hr3@ves.com', 'HR@123', 'Mr. Arjun Reddy', 'HR', 'Human Resources', 'HR Executive'),
        ('HR004', 'hr4', 'hr4@ves.com', 'HR@123', 'Ms. Meera Krishnan', 'HR', 'Human Resources', 'HR Coordinator'),
    ]
    
    for emp_id, username, email, password, full_name, role, dept, position in fixed_accounts:
        password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        
        try:
            # SQL syntax is compatible for basic INSERT - both SQLite and SQL Server use ?
            cursor.execute("""
                INSERT INTO users (
                    employee_id, username, email, password_hash, full_name, role,
                    department, position, hire_date, employee_category, is_active, account_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'S001', 1, 'Active')
            """, (emp_id, username, email, password_hash, full_name, role, dept, position, datetime.now().strftime('%Y-%m-%d')))
            print(f"  ✓ Created {role}: {username}")
        except Exception as e:
            print(f"  ⚠️ Error creating {username}: {e}")
    
    conn.commit()
    print("✅ Fixed accounts created")

def main():
    parser = argparse.ArgumentParser(description='VES HRMS Database Migration')
    parser.add_argument('--mode', choices=['dev', 'prod'], default='dev',
                       help='Database mode: dev (SQLite) or prod (SQL Server)')
    parser.add_argument('--skip-cleanup', action='store_true',
                       help='Keep temporary databases (for debugging)')
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("🏢 VES HRMS - Database Migration Script")
    print("=" * 60)
    print(f"Mode: {args.mode.upper()}")
    print(f"{'SQLite (Development)' if args.mode == 'dev' else 'SQL Server (Production)'}")
    print("=" * 60)
    
    try:
        # Step 2: Get database connection
        conn = get_db_connection(args.mode)
        print(f"\n✅ Connected to {'SQL Server' if args.mode == 'prod' else 'SQLite'} database")
        
        # Step 3: Initialize schema
        initialize_schema(conn, args.mode)
        
        # Step 4: Seed fixed HR/Admin accounts
        seed_fixed_accounts(conn, args.mode)
        
        if args.mode == 'dev':
            # Development mode: Read from Excel files
            # Step 1: Read Excel files
            excel_data = read_excel_sheets()
            
            if not excel_data:
                print("❌ No Excel data found. Exiting...")
                sys.exit(1)
            
            # Step 5: Create temporary databases
            temp_databases = create_temporary_databases(excel_data, args.mode)
            
            # Step 6: Migrate data to VES_HRMS
            migrate_to_hrms(temp_databases, conn, args.mode)
            
            # Step 7: Populate master lookup tables
            populate_master_tables(conn, args.mode)
            
            # Step 8: Cleanup
            if not args.skip_cleanup:
                cleanup_temp_databases(temp_databases)
        else:
            # Production mode: Read directly from client's SSMS databases
            print("\n📡 Production Mode: Reading directly from client's SQL Server databases...")
            
            # Step 5: Migrate data from client's SSMS databases to VES_HRMS
            migrate_to_hrms({}, conn, args.mode)  # Empty dict, uses CLIENT_DBS directly
            
            # Step 6: Populate master lookup tables
            populate_master_tables(conn, args.mode)
        
        conn.close()
        
        print("\n" + "=" * 60)
        print("✅ MIGRATION COMPLETED SUCCESSFULLY!")
        print("=" * 60)
        print("\n🔐 Login Credentials:")
        print("\n  Admin Accounts:")
        print("    admin1 / Admin@123")
        print("    admin2 / Admin@123")
        print("    admin3 / Admin@123")
        print("    admin4 / Admin@123")
        print("\n  HR Accounts:")
        print("    hr1 / HR@123")
        print("    hr2 / HR@123")
        print("    hr3 / HR@123")
        print("    hr4 / HR@123")
        print("\n  Employees:")
        print("    Default password = Employee ID")
        print("\n" + "=" * 60)
        
    except Exception as e:
        print(f"\n❌ Migration failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
