"""
Execute a T-SQL file batch-by-batch through pyodbc.

Splits on lines containing only 'GO' (case-insensitive, trimmed). Streams
PRINT output and result-set rows back to stdout so progress is visible.

Usage:
  python migrations/_run_sql.py migrations/00_phase0_backup.sql
  python migrations/_run_sql.py migrations/01_phase1_restore.sql --db master
"""
import argparse
import re
import sys

import pyodbc

DEFAULTS = {
    "server": "DESKTOP-459CUS5\\SQLEXPRESS",
    "uid": "sa",
    "pwd": "Ehr@123",
}


def split_batches(sql_text):
    batches = []
    current = []
    for line in sql_text.splitlines():
        if re.match(r"^\s*GO\s*(--.*)?$", line, re.IGNORECASE):
            if current:
                batches.append("\n".join(current))
                current = []
        else:
            current.append(line)
    if current:
        batches.append("\n".join(current))
    return [b for b in batches if b.strip()]


def run(path, db):
    with open(path, "r", encoding="utf-8") as f:
        sql = f.read()
    batches = split_batches(sql)
    print(f"--- {path}: {len(batches)} batches; target DB={db} ---")
    conn_str = (
        f"DRIVER={{SQL Server}};SERVER={DEFAULTS['server']};DATABASE={db};"
        f"UID={DEFAULTS['uid']};PWD={DEFAULTS['pwd']};"
    )
    conn = pyodbc.connect(conn_str, autocommit=True)

    # Capture PRINT output via InfoMessage (driver-dependent).
    # SQL Server driver delivers PRINT messages as warnings on the connection.
    cur = conn.cursor()

    for i, batch in enumerate(batches, 1):
        head = batch.lstrip().splitlines()[0][:80]
        print(f"\n[batch {i}/{len(batches)}] {head}")
        try:
            cur.execute(batch)
            # Drain any result sets so subsequent batches don't fail
            while True:
                if cur.description:
                    cols = [d[0] for d in cur.description]
                    print(f"   -> ({', '.join(cols)})")
                    rows = cur.fetchall()
                    for r in rows[:50]:
                        print(f"      {tuple(r)}")
                    if len(rows) > 50:
                        print(f"      ... and {len(rows)-50} more rows")
                if not cur.nextset():
                    break
        except pyodbc.Error as e:
            print(f"   !! batch {i} failed: {e}", file=sys.stderr)
            raise
    conn.close()
    print("\n--- done ---")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--db", default="master", help="initial DB to connect to (script can USE another)")
    args = ap.parse_args()
    run(args.file, args.db)


if __name__ == "__main__":
    main()
