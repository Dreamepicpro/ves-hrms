import pyodbc

conn = pyodbc.connect(
    'DRIVER={SQL Server};'
    'SERVER=DESKTOP-459CUS5\\SQLEXPRESS;'
    'DATABASE=ves_hrms;'
    'UID=sa;'
    'PWD=Ehr@123;'
    'Trusted_Connection=yes;'
    'TrustServerCertificate=yes;',
    autocommit=True
)

try:
    cursor = conn.cursor()
    cursor.execute("TRUNCATE TABLE canteen_logs")
    print("[OK] canteen_logs has been reset successfully.")
except Exception as e:
    print(f"[ERROR] Error resetting table: {e}")
finally:
    conn.close()
