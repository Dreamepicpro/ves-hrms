from engine.Db_connection import get_checkinout_db_connection, get_punch_table_name, get_available_punch_tables

print("=== CHECKING PUNCH DATABASE ===\n")

# Get available tables
print("1. Available DeviceLogs tables:")
tables = get_available_punch_tables()
if tables:
    for t in tables:
        print(f"   - {t}")
else:
    print("   No tables found!")

# Get current month's table
from datetime import datetime
current_table = get_punch_table_name()
print(f"\n2. Current month table: {current_table}")

# Connect and check data
conn = get_checkinout_db_connection()
if not conn:
    print("\n   ERROR: Could not connect to etimetracklite1 database!")
    exit(1)

cursor = conn.cursor()

# Check if current month table exists
print(f"\n3. Checking if '{current_table}' exists...")
cursor.execute(f"""
    SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = '{current_table}'
""")
if cursor.fetchone():
    print(f"   Table exists!")
    
    # Get record count
    cursor.execute(f"SELECT COUNT(*) as cnt FROM [{current_table}]")
    count = cursor.fetchone()['cnt']
    print(f"   Total records: {count}")
    
    # Get sample data
    print(f"\n4. Sample data from {current_table}:")
    cursor.execute(f"SELECT TOP 5 * FROM [{current_table}] ORDER BY LogDate DESC")
    rows = cursor.fetchall()
    if rows:
        for row in rows:
            print(f"   UserId: {row['UserId']}, LogDate: {row['LogDate']}, Direction: {row.get('Direction', 'N/A')}")
    else:
        print("   No records found!")
        
    # Get schema
    print(f"\n5. Table schema:")
    cursor.execute(f"""
        SELECT COLUMN_NAME, DATA_TYPE 
        FROM INFORMATION_SCHEMA.COLUMNS 
        WHERE TABLE_NAME = '{current_table}'
    """)
    for col in cursor.fetchall():
        print(f"   {col['COLUMN_NAME']}: {col['DATA_TYPE']}")
else:
    print(f"   Table '{current_table}' does NOT exist!")
    
    # List all tables in the database
    print("\n   Checking all tables in etimetracklite1:")
    cursor.execute("""
        SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES 
        WHERE TABLE_TYPE = 'BASE TABLE'
        ORDER BY TABLE_NAME
    """)
    all_tables = cursor.fetchall()
    for t in all_tables:
        print(f"   - {t['TABLE_NAME']}")

conn.close()
print("\n=== DONE ===")
