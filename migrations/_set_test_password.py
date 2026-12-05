"""List admin/HR users and (optionally) reset one's password for smoke testing."""
import argparse
import bcrypt
import pyodbc

CONN = (
    "DRIVER={SQL Server};SERVER=DESKTOP-459CUS5\\SQLEXPRESS;"
    "DATABASE=gla_hr_master;UID=sa;PWD=Ehr@123;"
)

ap = argparse.ArgumentParser()
ap.add_argument("--reset-username", help="username whose password should be set")
ap.add_argument("--new-password", default="smoke123")
args = ap.parse_args()

conn = pyodbc.connect(CONN, autocommit=True)
cur = conn.cursor()

print("--- Admin/HR/MD users ---")
cur.execute(
    "SELECT id, employee_id, username, email, role, account_status "
    "FROM users WHERE role IN ('Admin','HR','MD') ORDER BY role, username"
)
for r in cur.fetchall():
    print(f"  id={r[0]:4} emp={r[1]:10} user={r[2]:20} email={r[3] or '-':30} role={r[4]:6} status={r[5]}")

if args.reset_username:
    new_hash = bcrypt.hashpw(args.new_password.encode(), bcrypt.gensalt()).decode()
    cur.execute(
        "UPDATE users SET password_hash=?, must_change_password=0, account_status='Active' "
        "WHERE username=?",
        (new_hash, args.reset_username),
    )
    print(f"\nReset {args.reset_username}: rowcount={cur.rowcount}, new_password={args.new_password!r}")
conn.close()
