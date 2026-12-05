# Test script to verify punch records API
import requests
import json

# First, test the punch records API directly without auth
from engine.Db_connection import get_db_connection, get_checkinout_db_connection, get_punch_table_name

# Test the punch data retrieval logic directly
print("Testing punch records retrieval...")

punch_conn = get_checkinout_db_connection()
if not punch_conn:
    print("ERROR: Could not connect to punch database")
    exit(1)

# Get punch records
table = get_punch_table_name()
punch_cursor = punch_conn.cursor()

# Get a few records
punch_cursor.execute(f"""
    SELECT TOP 10
        DeviceLogId as id,
        UserId as employee_id,
        LogDate as punch_datetime,
        Direction as direction,
        CAST(LogDate AS DATE) as punch_date,
        CAST(LogDate AS TIME) as punch_time
    FROM [{table}]
    ORDER BY LogDate DESC
""")
rows = punch_cursor.fetchall()
print(f"\nFound {len(rows)} punch records")

# Get employee IDs
employee_ids = list(set(str(row['employee_id']) for row in rows))
print(f"Unique employee IDs: {employee_ids}")

# Fetch employee details from HR DB
conn = get_db_connection()
cursor = conn.cursor()

placeholders = ','.join(['?' for _ in employee_ids])
cursor.execute(f"""
    SELECT employee_id, full_name, department, employee_category 
    FROM users 
    WHERE employee_id IN ({placeholders})
""", employee_ids)
emp_rows = cursor.fetchall()
print(f"\nFound {len(emp_rows)} matching employees in HR database")

employee_details = {}
for emp in emp_rows:
    employee_details[str(emp['employee_id'])] = {
        'employee_name': emp['full_name'] or 'Unknown',
        'department': emp['department'] or 'N/A',
        'employee_category': emp['employee_category'] or 'N/A'
    }

# Format records as API would
print("\n--- Sample API Response Records ---")
for row in rows[:5]:
    emp_id = str(row['employee_id'])
    emp_info = employee_details.get(emp_id, {
        'employee_name': 'Unknown',
        'department': 'N/A',
        'employee_category': 'N/A'
    })
    direction = row['direction'] or 'in'
    record = {
        'id': row['id'],
        'employee_id': emp_id,
        'punch_date': str(row['punch_date']),
        'punch_time': str(row['punch_time']),
        'direction': direction,
        'column_name': 'Punch In' if direction.lower() == 'in' else 'Punch Out',
        'punch_datetime': str(row['punch_datetime']),
        'employee_name': emp_info['employee_name'],
        'department': emp_info['department'],
        'employee_category': emp_info['employee_category']
    }
    print(json.dumps(record, indent=2))
    print("---")

punch_conn.close()
conn.close()
print("\nTest completed successfully!")
