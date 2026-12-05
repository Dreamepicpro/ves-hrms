"""
Read-only schema introspection for eHR + ves_hrms.
Outputs JSON snapshots used to ground the migration scripts in actual column shapes.

Run once: python migrations/_introspect_schemas.py
"""
import json
import os
import sys
import pyodbc

SERVER = "DESKTOP-459CUS5\\SQLEXPRESS"
UID = "sa"
PWD = "Ehr@123"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))


def conn(dbname):
    return pyodbc.connect(
        f"DRIVER={{SQL Server}};SERVER={SERVER};DATABASE={dbname};UID={UID};PWD={PWD};"
    )


def dump_schema(dbname):
    out = {"database": dbname, "tables": {}, "foreign_keys": [], "row_counts": {}}
    with conn(dbname) as c:
        cur = c.cursor()

        cur.execute(
            """
            SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH,
                   IS_NULLABLE, COLUMN_DEFAULT, ORDINAL_POSITION
            FROM INFORMATION_SCHEMA.COLUMNS
            ORDER BY TABLE_NAME, ORDINAL_POSITION
            """
        )
        for r in cur.fetchall():
            t = r[0]
            out["tables"].setdefault(t, []).append(
                {
                    "column": r[1],
                    "type": r[2],
                    "max_len": r[3],
                    "nullable": r[4],
                    "default": r[5],
                    "pos": r[6],
                }
            )

        cur.execute(
            """
            SELECT
                fk.name AS fk_name,
                tp.name AS parent_table, cp.name AS parent_col,
                tr.name AS ref_table,    cr.name AS ref_col,
                fk.delete_referential_action_desc
            FROM sys.foreign_keys fk
            JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id
            JOIN sys.tables  tp ON tp.object_id = fkc.parent_object_id
            JOIN sys.columns cp ON cp.object_id = fkc.parent_object_id
                                AND cp.column_id = fkc.parent_column_id
            JOIN sys.tables  tr ON tr.object_id = fkc.referenced_object_id
            JOIN sys.columns cr ON cr.object_id = fkc.referenced_object_id
                                AND cr.column_id = fkc.referenced_column_id
            ORDER BY tp.name, fk.name
            """
        )
        for r in cur.fetchall():
            out["foreign_keys"].append(
                {
                    "name": r[0],
                    "parent_table": r[1],
                    "parent_col": r[2],
                    "ref_table": r[3],
                    "ref_col": r[4],
                    "on_delete": r[5],
                }
            )

        for t in out["tables"]:
            try:
                cur.execute(f"SELECT COUNT(*) FROM [{t}]")
                out["row_counts"][t] = cur.fetchone()[0]
            except Exception as e:
                out["row_counts"][t] = f"ERR: {e}"

    return out


def main():
    for db in ("eHR", "ves_hrms"):
        try:
            data = dump_schema(db)
        except Exception as e:
            print(f"[!] {db}: {e}", file=sys.stderr)
            continue
        path = os.path.join(OUT_DIR, f"_schema_{db.lower()}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)
        print(
            f"{db}: {len(data['tables'])} tables, {len(data['foreign_keys'])} FKs "
            f"-> {path}"
        )


if __name__ == "__main__":
    main()
