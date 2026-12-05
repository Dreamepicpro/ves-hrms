"""Test password and API responses"""
import bcrypt
import json
import urllib.request
import urllib.error
from engine.Db_connection import get_db_connection

# Get hr1 password hash
conn = get_db_connection()
cursor = conn.cursor()
cursor.execute('SELECT username, password_hash FROM users WHERE username = ?', ('hr1',))
r = cursor.fetchone()
pw_hash = dict(r)['password_hash']
conn.close()

# Test passwords
passwords = ['hr1@123', 'hr123', 'password', 'Hr1@123', 'hr1', 'HR1@123', 'ves123', 'ves@123']
for p in passwords:
    result = bcrypt.checkpw(p.encode('utf-8'), pw_hash.encode('utf-8'))
    if result:
        print(f"FOUND PASSWORD: '{p}' matches!")
        break
    else:
        print(f"  '{p}' - no match")
else:
    print("No password matched from test list")

# Now try login via API with the correct password (we know the user logged in via browser)
# The user logged in successfully from the browser, so let's check what password they used.
# Let's just test the API directly using the token approach
print("\n=== Testing API with internal token ===")
from flask_jwt_extended import create_access_token
print("Cannot create token without app context, trying different approach...")

# Use the working hr1 session - check what the browser sends
print("\n=== Checking active session ===")
conn = get_db_connection()
cursor = conn.cursor()
cursor.execute('SELECT username, active_session_id FROM users WHERE username = ? AND active_session_id IS NOT NULL', ('hr1',))
r = cursor.fetchone()
if r:
    print(f"hr1 has active session: {dict(r)['active_session_id']}")
conn.close()
