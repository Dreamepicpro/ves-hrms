"""
Leave System Migration Script
=============================
Migrates the leave system from CL/SL/EL to EL-only (12 days/year, Jan-Dec).

Rules:
- 12 EL credited at year start (Jan 1)
- Max 1 EL per month usage
- Half-day leave allowed (counts as 0.5 day)
- Carry forward unused EL to next year
- Carried forward leaves expire after 1 year
- No CL or SL

Database: ves_hrms (SQL Server)
Tables modified: leave_balances, leave_applications (constraint), leave_history
"""

import pyodbc
from datetime import datetime

SQLSERVER_CONN_STR = (
    "DRIVER={SQL Server};"
    "SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=ves_hrms;"
    "UID=sa;"
    "PWD=Ehr@123;"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)

def run_migration():
    conn = pyodbc.connect(SQLSERVER_CONN_STR, autocommit=True)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("LEAVE SYSTEM MIGRATION - EL Only (12 days/year)")
    print("=" * 60)
    
    # --------------------------------------------------------
    # Step 1: Add new columns to leave_balances if not exist
    # --------------------------------------------------------
    print("\n[1/5] Updating leave_balances table schema...")
    
    # Check existing columns
    cursor.execute("""
        SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS 
        WHERE TABLE_NAME = 'leave_balances' AND TABLE_SCHEMA = 'dbo'
    """)
    existing_cols = [row[0] for row in cursor.fetchall()]
    print(f"  Existing columns: {existing_cols}")
    
    # Add el_total if not exists
    if 'el_total' not in existing_cols:
        cursor.execute("ALTER TABLE leave_balances ADD el_total DECIMAL(5,1) DEFAULT 12")
        print("  + Added el_total column")
    
    # Add el_used if not exists
    if 'el_used' not in existing_cols:
        cursor.execute("ALTER TABLE leave_balances ADD el_used DECIMAL(5,1) DEFAULT 0")
        print("  + Added el_used column")
    
    # Add el_available if not exists  
    if 'el_available' not in existing_cols:
        cursor.execute("ALTER TABLE leave_balances ADD el_available DECIMAL(5,1) DEFAULT 12")
        print("  + Added el_available column")
    
    # Add carry_forward_days if not exists
    if 'carry_forward_days' not in existing_cols:
        cursor.execute("ALTER TABLE leave_balances ADD carry_forward_days DECIMAL(5,1) DEFAULT 0")
        print("  + Added carry_forward_days column")
    
    # Ensure carried_forward and carry_forward_expiry exist (they do from schema check)
    if 'carried_forward' not in existing_cols:
        cursor.execute("ALTER TABLE leave_balances ADD carried_forward DECIMAL(5,1) DEFAULT 0")
        print("  + Added carried_forward column")
    
    if 'carry_forward_expiry' not in existing_cols:
        cursor.execute("ALTER TABLE leave_balances ADD carry_forward_expiry DATE NULL")
        print("  + Added carry_forward_expiry column")
    
    # --------------------------------------------------------
    # Step 2: Initialize leave_balances for current year (2026)
    # --------------------------------------------------------
    print("\n[2/5] Initializing EL balances for 2026...")
    
    current_year = datetime.now().year
    
    # Update existing 2026 records to have correct EL values
    cursor.execute(f"""
        UPDATE leave_balances 
        SET el_total = 12, 
            el_used = 0, 
            el_available = 12,
            carry_forward_days = ISNULL(carried_forward, 0),
            updated_at = GETDATE()
        WHERE leave_year = {current_year} 
          AND (el_total IS NULL OR el_total = 0)
    """)
    updated = cursor.rowcount
    print(f"  Updated {updated} existing records for {current_year}")
    
    # Insert records for employees who don't have 2026 balance yet
    cursor.execute(f"""
        INSERT INTO leave_balances (employee_id, leave_year, el_total, el_used, el_available, carry_forward_days, carried_forward, created_at, updated_at)
        SELECT u.employee_id, {current_year}, 12, 0, 12, 0, 0, GETDATE(), GETDATE()
        FROM users u
        WHERE u.is_active = 1
          AND u.employee_id NOT IN (
            SELECT employee_id FROM leave_balances WHERE leave_year = {current_year}
          )
    """)
    inserted = cursor.rowcount
    print(f"  Inserted {inserted} new records for {current_year}")
    
    # --------------------------------------------------------
    # Step 3: Handle carry forward from 2025
    # --------------------------------------------------------
    print("\n[3/5] Processing carry forward from 2025...")
    
    prev_year = current_year - 1
    
    # Check if any 2025 records exist
    cursor.execute(f"SELECT COUNT(*) FROM leave_balances WHERE leave_year = {prev_year}")
    prev_count = cursor.fetchone()[0]
    
    if prev_count > 0:
        # Calculate unused EL from 2025 and carry forward to 2026
        # earned_leave column in 2025 records represents remaining balance
        cursor.execute(f"""
            UPDATE lb2026
            SET lb2026.carry_forward_days = ISNULL(lb2025.earned_leave, 0),
                lb2026.carried_forward = ISNULL(lb2025.earned_leave, 0),
                lb2026.carry_forward_expiry = DATEADD(YEAR, 1, DATEFROMPARTS({current_year}, 1, 1)),
                lb2026.el_available = lb2026.el_total + ISNULL(lb2025.earned_leave, 0),
                lb2026.updated_at = GETDATE()
            FROM leave_balances lb2026
            INNER JOIN leave_balances lb2025 ON lb2026.employee_id = lb2025.employee_id
            WHERE lb2026.leave_year = {current_year}
              AND lb2025.leave_year = {prev_year}
              AND ISNULL(lb2025.earned_leave, 0) > 0
        """)
        cf_updated = cursor.rowcount
        print(f"  Carried forward EL for {cf_updated} employees from {prev_year}")
    else:
        print(f"  No {prev_year} records found, skipping carry forward")
    
    # --------------------------------------------------------
    # Step 4: Verify leave_history table structure
    # --------------------------------------------------------
    print("\n[4/5] Verifying leave_history table...")
    
    cursor.execute("""
        SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES 
        WHERE TABLE_NAME = 'leave_history' AND TABLE_SCHEMA = 'dbo'
    """)
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
            CREATE TABLE leave_history (
                id INT IDENTITY(1,1) PRIMARY KEY,
                employee_id NVARCHAR(50) NOT NULL,
                application_id INT NULL,
                action_type NVARCHAR(20) NOT NULL,
                action_by NVARCHAR(50) NULL,
                action_date DATETIME2 DEFAULT GETDATE(),
                leave_days DECIMAL(4,1) NULL,
                balance_before DECIMAL(4,1) NULL,
                balance_after DECIMAL(4,1) NULL,
                remarks NVARCHAR(500) NULL,
                created_at DATETIME2 DEFAULT GETDATE()
            )
        """)
        print("  Created leave_history table")
    else:
        print("  leave_history table already exists")
    
    # Add leave_year column to leave_history if not present
    cursor.execute("""
        SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS 
        WHERE TABLE_NAME = 'leave_history' AND COLUMN_NAME = 'leave_year'
    """)
    if not cursor.fetchone():
        cursor.execute("ALTER TABLE leave_history ADD leave_year INT NULL")
        print("  + Added leave_year column to leave_history")
    
    # Add leave_type column to leave_history if not present
    cursor.execute("""
        SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS 
        WHERE TABLE_NAME = 'leave_history' AND COLUMN_NAME = 'leave_type'
    """)
    if not cursor.fetchone():
        cursor.execute("ALTER TABLE leave_history ADD leave_type NVARCHAR(20) NULL")
        print("  + Added leave_type column to leave_history")
    
    # --------------------------------------------------------
    # Step 5: Add is_half_day and half_day_session to leave_applications if not present
    # --------------------------------------------------------
    print("\n[5/5] Updating leave_applications table...")
    
    cursor.execute("""
        SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS 
        WHERE TABLE_NAME = 'leave_applications' AND TABLE_SCHEMA = 'dbo'
    """)
    la_cols = [row[0] for row in cursor.fetchall()]
    
    if 'is_half_day' not in la_cols:
        cursor.execute("ALTER TABLE leave_applications ADD is_half_day BIT DEFAULT 0")
        print("  + Added is_half_day column")
    
    if 'half_day_session' not in la_cols:
        cursor.execute("ALTER TABLE leave_applications ADD half_day_session NVARCHAR(20) NULL")
        print("  + Added half_day_session column")
    
    # Allow decimal for total_days (for half-day: 0.5)
    try:
        cursor.execute("ALTER TABLE leave_applications ALTER COLUMN total_days DECIMAL(5,1) NOT NULL")
        print("  ~ Changed total_days to DECIMAL(5,1) for half-day support")
    except Exception as e:
        print(f"  ! Could not alter total_days type: {e}")
    
    conn.commit()
    conn.close()
    
    print("\n" + "=" * 60)
    print("MIGRATION COMPLETED SUCCESSFULLY!")
    print("=" * 60)
    print(f"\nLeave Policy (effective {current_year}):")
    print("  - Leave Type: EL (Earned Leave) only")
    print("  - Annual Quota: 12 days (credited Jan 1)")
    print("  - Monthly Limit: 1 day max usage per month")
    print("  - Half-day: Allowed (counts as 0.5 day)")
    print("  - Carry Forward: Yes (expires after 1 year)")
    print("  - No CL or SL")


if __name__ == '__main__':
    run_migration()
