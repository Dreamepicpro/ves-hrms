"""Check Employee and Category table schemas in eHR database"""
from engine.Db_connection import get_ehr_db_connection

conn = get_ehr_db_connection()
if conn:
    cursor = conn.cursor()
    
    print("=" * 60)
    print("Checking tables in eHR database")
    print("=" * 60)
    
    # List all tables
    cursor.execute("""
        SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES 
        WHERE TABLE_TYPE = 'BASE TABLE'
        ORDER BY TABLE_NAME
    """)
    tables = cursor.fetchall()
    print("\nAll tables:")
    for t in tables:
        print(f"  - {t.TABLE_NAME}")
    
    # Check for Employee table
    print("\n" + "=" * 60)
    print("Looking for Employee/Emp tables:")
    for t in tables:
        if 'emp' in t.TABLE_NAME.lower():
            print(f"  - {t.TABLE_NAME}")
    
    # Check Category table schema
    print("\n" + "=" * 60)
    print("Category table columns:")
    cursor.execute("""
        SELECT COLUMN_NAME, DATA_TYPE 
        FROM INFORMATION_SCHEMA.COLUMNS 
        WHERE TABLE_NAME = 'Category'
        ORDER BY ORDINAL_POSITION
    """)
    cols = cursor.fetchall()
    for col in cols:
        print(f"  - {col.COLUMN_NAME} ({col.DATA_TYPE})")
    
    # Check Shift table schema
    print("\n" + "=" * 60)
    print("Shift table columns:")
    cursor.execute("""
        SELECT COLUMN_NAME, DATA_TYPE 
        FROM INFORMATION_SCHEMA.COLUMNS 
        WHERE TABLE_NAME = 'Shift'
        ORDER BY ORDINAL_POSITION
    """)
    cols = cursor.fetchall()
    for col in cols:
        print(f"  - {col.COLUMN_NAME} ({col.DATA_TYPE})")
    
    # Check for tables that might store employee shift
    print("\n" + "=" * 60)
    print("Employee table columns (looking for shift column):")
    cursor.execute("""
        SELECT COLUMN_NAME, DATA_TYPE 
        FROM INFORMATION_SCHEMA.COLUMNS 
        WHERE TABLE_NAME = 'Employee'
        ORDER BY ORDINAL_POSITION
    """)
    cols = cursor.fetchall()
    if cols:
        for col in cols:
            print(f"  - {col.COLUMN_NAME} ({col.DATA_TYPE})")
    else:
        print("  (No Employee table found, checking for Emp)")
        cursor.execute("""
            SELECT COLUMN_NAME, DATA_TYPE 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_NAME = 'Emp'
            ORDER BY ORDINAL_POSITION
        """)
        cols = cursor.fetchall()
        for col in cols:
            print(f"  - {col.COLUMN_NAME} ({col.DATA_TYPE})")
    
    conn.close()
else:
    print("Could not connect to eHR database")
