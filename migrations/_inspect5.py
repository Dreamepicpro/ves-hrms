"""Discover primary keys, identities, and unique indexes on ves_hrms."""
import pyodbc

c = pyodbc.connect(
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=ves_hrms;UID=sa;PWD=Ehr@123;"
)
cur = c.cursor()

print("--- Primary keys per ves_hrms table ---")
cur.execute(
    """
    SELECT
        OBJECT_NAME(ic.object_id) AS table_name,
        c.name AS pk_column,
        ic.key_ordinal,
        i.name AS pk_name
    FROM sys.indexes i
    JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
    JOIN sys.columns c        ON c.object_id  = ic.object_id AND c.column_id   = ic.column_id
    WHERE i.is_primary_key = 1
      AND OBJECT_NAME(i.object_id) NOT LIKE 'sys%'
    ORDER BY OBJECT_NAME(ic.object_id), ic.key_ordinal
    """
)
pks = {}
for r in cur.fetchall():
    pks.setdefault(r[0], []).append(r[1])
for t, cols in pks.items():
    print(f"  {t:35} PK = ({', '.join(cols)})")

print("\n--- IDENTITY columns ---")
cur.execute(
    """
    SELECT OBJECT_NAME(c.object_id) AS table_name, c.name
    FROM sys.columns c
    WHERE c.is_identity = 1
      AND OBJECT_NAME(c.object_id) NOT LIKE 'sys%'
    ORDER BY OBJECT_NAME(c.object_id)
    """
)
for r in cur.fetchall():
    print(f"  {r[0]:35} IDENTITY: {r[1]}")

print("\n--- Unique indexes (non-PK) ---")
cur.execute(
    """
    SELECT OBJECT_NAME(ic.object_id) AS table_name, c.name, i.name AS idx_name
    FROM sys.indexes i
    JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
    JOIN sys.columns c        ON c.object_id  = ic.object_id AND c.column_id   = ic.column_id
    WHERE i.is_unique_constraint = 1 AND i.is_primary_key = 0
      AND OBJECT_NAME(i.object_id) NOT LIKE 'sys%'
    ORDER BY OBJECT_NAME(ic.object_id)
    """
)
for r in cur.fetchall():
    print(f"  {r[0]:35} UNIQUE: {r[1]} ({r[2]})")
c.close()
