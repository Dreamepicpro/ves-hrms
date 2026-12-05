"""Inspect eHR's data file sizes (allocated vs used) and the backup's contents."""
import pyodbc

c = pyodbc.connect(
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=eHR;UID=sa;PWD=Ehr@123;"
)
cur = c.cursor()

print("--- eHR data files (allocated MB / used MB) ---")
cur.execute(
    """
    SELECT
        name AS logical_name,
        physical_name,
        type_desc,
        size * 8 / 1024 AS size_mb,
        FILEPROPERTY(name, 'SpaceUsed') * 8 / 1024 AS used_mb
    FROM sys.database_files
    """
)
for r in cur.fetchall():
    print(f"  {r[0]:25} type={r[2]:10} size={r[3]} MB  used={r[4]} MB  path={r[1]}")

print("\n--- Backup FILELISTONLY (logical name + allocated size) ---")
c2 = pyodbc.connect(
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=master;UID=sa;PWD=Ehr@123;"
)
cur2 = c2.cursor()
cur2.execute(
    "RESTORE FILELISTONLY FROM DISK = 'D:\\Backups\\eHR_pre_migration_2026-04-30.bak'"
)
desc = [d[0] for d in cur2.description]
for r in cur2.fetchall():
    name, phys, type_, _, size = r[0], r[1], r[2], r[3], r[4]
    print(f"  {name:25} type={type_} size={size} bytes ({size//1024//1024} MB)  path={phys}")

c.close()
c2.close()
