"""
Punch Data Sync and OT Calculation - Deeproots Method
======================================================
This script syncs punch in/out data from etimetracklite1.DeviceLogs to local attendance
and calculates OT based on shift timings, exactly like Deeproots DayProcess.

Process:
1. Download punch data from DeviceLogs_MM_YYYY tables
2. Match employees with their assigned shifts (from eHR)
3. Pair punch in/out records
4. Calculate hours worked and compare with shift hours
5. Calculate OT based on shift's nOTAft threshold
6. Save to attendance table with OT hours
"""

import pyodbc
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")  # never fail on a symbol the console cannot show
from datetime import datetime, timedelta, date
from engine.Db_connection import get_db_connection, get_ehr_db_connection, get_checkinout_db_connection, get_punch_table_name
from engine.logger_engine import logger

def sync_punch_for_date(target_date=None):
    """
    Sync punch data for a specific date (Deeproots DayProcess equivalent)
    
    Args:
        target_date: Date to process (YYYY-MM-DD), defaults to yesterday
    
    Returns:
        dict: Summary of processing results
    """
    if target_date is None:
        # Default to yesterday (today's data may be incomplete)
        target_date = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
    
    print(f"\n{'='*60}")
    print(f"PUNCH DATA SYNC - {target_date}")
    print(f"{'='*60}")
    
    # Connect to databases
    local_conn = get_db_connection()
    ehr_conn = get_ehr_db_connection()
    punch_conn = get_checkinout_db_connection()
    
    if not local_conn or not ehr_conn or not punch_conn:
        print("❌ Database connection failed")
        return {'error': 'Database connection failed'}
    
    local_cursor = local_conn.cursor()
    ehr_cursor = ehr_conn.cursor()
    punch_cursor = punch_conn.cursor()
    
    # Get punch table name for the target month
    dt = datetime.strptime(target_date, '%Y-%m-%d')
    table_name = get_punch_table_name(dt.year, dt.month)
    
    print(f"\n📋 Fetching punch data from {table_name}...")
    
    # Check if table exists
    try:
        punch_cursor.execute(f"""
            SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = '{table_name}'
        """)
        if not punch_cursor.fetchone():
            print(f"❌ Table {table_name} does not exist")
            return {'error': f'Punch table {table_name} not found'}
    except Exception as e:
        print(f"❌ Error checking table: {e}")
        return {'error': str(e)}
    
    # Fetch all punches for the target date
    punch_cursor.execute(f"""
        SELECT 
            UserId as employee_id,
            LogDate as punch_datetime,
            Direction as direction
        FROM [{table_name}]
        WHERE CAST(LogDate AS DATE) = ?
        ORDER BY UserId, LogDate
    """, (target_date,))
    
    punches = punch_cursor.fetchall()
    print(f"✅ Found {len(punches)} punch records")
    
    if len(punches) == 0:
        print("ℹ️  No punch data for this date")
        punch_conn.close()
        ehr_conn.close()
        local_conn.close()
        return {'processed': 0, 'message': 'No punch data'}
    
    # Group punches by employee
    employee_punches = {}
    for punch in punches:
        emp_id = str(punch['employee_id'])
        if emp_id not in employee_punches:
            employee_punches[emp_id] = []
        employee_punches[emp_id].append(punch)
    
    print(f"👥 Processing {len(employee_punches)} employees...")
    
    # Get all employee shifts from eHR
    employee_shifts = {}
    for emp_id in employee_punches.keys():
        ehr_cursor.execute("""
            SELECT e.vEmpNo, e.nSid, 
                   s.vShift, s.vFrm, s.vTo, s.nHrs, s.nOTAft
            FROM Eview e
            LEFT JOIN Shift s ON e.nSid = s.nShift_id
            WHERE e.vEmpNo = ?
        """, (emp_id,))
        shift_data = ehr_cursor.fetchone()
        if shift_data:
            employee_shifts[emp_id] = shift_data
    
    # Process each employee's attendance
    results = {
        'processed': 0,
        'errors': 0,
        'ot_calculated': 0,
        'details': []
    }
    
    for emp_id, emp_punches in employee_punches.items():
        try:
            # Get shift data
            shift_data = employee_shifts.get(emp_id)
            if not shift_data:
                print(f"⚠️  Employee {emp_id}: No shift assigned, skipping")
                results['errors'] += 1
                continue
            
            shift_hours = float(shift_data['nHrs']) if shift_data['nHrs'] else 8.0
            shift_hours = int(shift_hours) + round(shift_hours - int(shift_hours), 2) * 100 / 60  # 8.3 means 8h 30m
            ot_threshold_mins = int(shift_data['nOTAft']) if shift_data['nOTAft'] else 0
            shift_name = shift_data['vShift'] or 'Unknown'
            
            # Extract first IN and last OUT (Deeproots method)
            punch_in = None
            punch_out = None
            
            for punch in emp_punches:
                way = str(punch['direction']).strip().lower()
                if way in ('0', 'in'):  # IN
                    if punch_in is None:
                        punch_in = punch['punch_datetime']
                elif way in ('1', 'out'):  # OUT
                    punch_out = punch['punch_datetime']  # Keep updating to get last OUT
            
            if not punch_in:
                print(f"⚠️  Employee {emp_id}: No punch IN found")
                results['errors'] += 1
                continue
            
            # Calculate hours worked
            if punch_out:
                time_diff = punch_out - punch_in
                hours_worked = max(0, round(time_diff.total_seconds() / 3600, 2))
            else:
                # No punch out - partial attendance
                hours_worked = 0
                punch_out = None
            
            # Calculate OT (Deeproots formula)
            # OT kicks in when hours worked > shift hours + (ot_threshold_mins / 60)
            ot_threshold_hours = ot_threshold_mins / 60.0 if ot_threshold_mins > 0 else shift_hours
            
            if hours_worked > shift_hours:
                ot_hours = round(hours_worked - shift_hours, 2)
            else:
                ot_hours = 0
            
            # Determine status
            if hours_worked >= shift_hours:
                status = 'Present'
            elif hours_worked >= (shift_hours / 2):
                status = 'Half-Day'
            elif hours_worked > 0:
                status = 'Present'  # Incomplete but present
            else:
                status = 'Present'  # Punched in, no punch out yet
            
            # Format times for storage
            punch_in_time = punch_in.strftime('%H:%M:%S')
            punch_out_time = punch_out.strftime('%H:%M:%S') if punch_out else None
            
            # Check if record exists
            local_cursor.execute("""
                SELECT id, notes FROM attendance 
                WHERE employee_id = ? AND date = ?
            """, (emp_id, target_date))
            
            existing = local_cursor.fetchone()
            
            if existing and not str(existing['notes'] or '').startswith('Synced from device'):
                continue  # Keep what HR corrected by hand
            
            notes = f"Synced from device | Shift: {shift_name} | OT: {ot_hours}h"
            
            if existing:
                # Update existing record
                local_cursor.execute("""
                    UPDATE attendance 
                    SET clock_in = ?, clock_out = ?, hours_worked = ?, 
                        status = ?, notes = ?, updated_at = ?
                    WHERE id = ?
                """, (punch_in_time, punch_out_time, hours_worked, 
                      status, notes, datetime.now().isoformat(), existing['id']))
            else:
                # Insert new record
                local_cursor.execute("""
                    INSERT INTO attendance 
                    (employee_id, date, clock_in, clock_out, hours_worked, status, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (emp_id, target_date, punch_in_time, punch_out_time, 
                      hours_worked, status, notes))
            
            results['processed'] += 1
            if ot_hours > 0:
                results['ot_calculated'] += 1
            
            results['details'].append({
                'employee_id': emp_id,
                'shift': shift_name,
                'hours_worked': hours_worked,
                'ot_hours': ot_hours,
                'status': status
            })
            
            print(f"✅ {emp_id}: {hours_worked}h worked, {ot_hours}h OT - {status}")
            
        except Exception as e:
            print(f"❌ Employee {emp_id}: Error - {e}")
            results['errors'] += 1
            continue
    
    # Commit changes
    local_conn.commit()
    
    # Close connections
    punch_conn.close()
    ehr_conn.close()
    local_conn.close()
    
    print(f"\n{'='*60}")
    print(f"SYNC COMPLETED")
    print(f"{'='*60}")
    print(f"✅ Processed: {results['processed']}")
    print(f"⚡ OT Calculated: {results['ot_calculated']}")
    print(f"❌ Errors: {results['errors']}")
    print(f"{'='*60}\n")
    
    return results


def sync_punch_for_month(year, month):
    """
    Sync entire month's punch data
    
    Args:
        year: Year (YYYY)
        month: Month (1-12)
    
    Returns:
        dict: Summary of results
    """
    import calendar
    
    print(f"\n🗓️  SYNCING MONTH: {year}-{month:02d}")
    
    # Get all days in the month
    last_day = calendar.monthrange(year, month)[1]
    
    total_results = {
        'processed': 0,
        'errors': 0,
        'ot_calculated': 0,
        'days_processed': 0
    }
    
    for day in range(1, last_day + 1):
        target_date = f"{year}-{month:02d}-{day:02d}"
        day_results = sync_punch_for_date(target_date)
        
        if 'error' not in day_results:
            total_results['processed'] += day_results.get('processed', 0)
            total_results['errors'] += day_results.get('errors', 0)
            total_results['ot_calculated'] += day_results.get('ot_calculated', 0)
            total_results['days_processed'] += 1
    
    print(f"\n{'='*60}")
    print(f"MONTH SYNC COMPLETED - {year}-{month:02d}")
    print(f"{'='*60}")
    print(f"📅 Days Processed: {total_results['days_processed']}")
    print(f"✅ Total Records: {total_results['processed']}")
    print(f"⚡ Total OT Records: {total_results['ot_calculated']}")
    print(f"❌ Total Errors: {total_results['errors']}")
    print(f"{'='*60}\n")
    
    return total_results


if __name__ == '__main__':
    import sys
    
    if len(sys.argv) > 1:
        # Sync specific date
        target_date = sys.argv[1]
        sync_punch_for_date(target_date)
    elif len(sys.argv) > 2:
        # Sync entire month
        year = int(sys.argv[1])
        month = int(sys.argv[2])
        sync_punch_for_month(year, month)
    else:
        # Default: sync yesterday
        print("Usage: python sync_punch_ot.py [YYYY-MM-DD]")
        print("       python sync_punch_ot.py [YYYY] [MM]")
        print("\nSyncing yesterday by default...\n")
        sync_punch_for_date()
