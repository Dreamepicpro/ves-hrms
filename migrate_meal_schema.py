"""
Migration script: Add amount, is_ot_meal, employee_name columns to canteen_logs and meal_tokens tables
"""
import pyodbc

CONN_STR = (
    "DRIVER={SQL Server};"
    "SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=ves_hrms;"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)

def run_migration():
    conn = pyodbc.connect(CONN_STR, autocommit=True)
    cursor = conn.cursor()

    # --- canteen_logs ---
    print("=== Migrating canteen_logs ===")

    # Check existing columns
    cursor.execute("""
        SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME='canteen_logs'
    """)
    existing_cols = {row[0] for row in cursor.fetchall()}
    print(f"  Existing columns: {existing_cols}")

    if 'amount' not in existing_cols:
        cursor.execute("ALTER TABLE canteen_logs ADD amount DECIMAL(10,2) DEFAULT 0")
        print("  Added: amount")
    else:
        print("  Skipped: amount (already exists)")

    if 'is_ot_meal' not in existing_cols:
        cursor.execute("ALTER TABLE canteen_logs ADD is_ot_meal BIT DEFAULT 0")
        print("  Added: is_ot_meal")
    else:
        print("  Skipped: is_ot_meal (already exists)")

    if 'employee_name' not in existing_cols:
        cursor.execute("ALTER TABLE canteen_logs ADD employee_name NVARCHAR(200)")
        print("  Added: employee_name")
    else:
        print("  Skipped: employee_name (already exists)")

    if 'employee_category' not in existing_cols:
        cursor.execute("ALTER TABLE canteen_logs ADD employee_category NVARCHAR(20)")
        print("  Added: employee_category")
    else:
        print("  Skipped: employee_category (already exists)")

    # --- meal_tokens ---
    print("\n=== Migrating meal_tokens ===")

    cursor.execute("""
        SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME='meal_tokens'
    """)
    existing_cols = {row[0] for row in cursor.fetchall()}
    print(f"  Existing columns: {existing_cols}")

    if 'amount' not in existing_cols:
        cursor.execute("ALTER TABLE meal_tokens ADD amount DECIMAL(10,2) DEFAULT 0")
        print("  Added: amount")
    else:
        print("  Skipped: amount (already exists)")

    if 'is_ot_meal' not in existing_cols:
        cursor.execute("ALTER TABLE meal_tokens ADD is_ot_meal BIT DEFAULT 0")
        print("  Added: is_ot_meal")
    else:
        print("  Skipped: is_ot_meal (already exists)")

    # Verify final state
    print("\n=== Final canteen_logs schema ===")
    cursor.execute("""
        SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME='canteen_logs' ORDER BY ORDINAL_POSITION
    """)
    for row in cursor.fetchall():
        print(f"  {row[0]} ({row[1]})")

    print("\n=== Final meal_tokens schema ===")
    cursor.execute("""
        SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME='meal_tokens' ORDER BY ORDINAL_POSITION
    """)
    for row in cursor.fetchall():
        print(f"  {row[0]} ({row[1]})")

    conn.close()
    print("\nMigration complete!")

if __name__ == "__main__":
    run_migration()
