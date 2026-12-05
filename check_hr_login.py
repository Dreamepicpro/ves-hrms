"""Check HR login credentials in database"""
from engine.Db_connection import get_db_connection
import bcrypt

print("=== Checking HR Login Credentials ===\n")

conn = get_db_connection()
cursor = conn.cursor()

# Check for hr1 user
cursor.execute("SELECT employee_id, username, password_hash, role, is_active FROM users WHERE username = 'hr1'")
user = cursor.fetchone()

if user:
    print(f"[OK] User found:")
    print(f"  Employee ID: {user['employee_id']}")
    print(f"  Username: {user['username']}")
    print(f"  Role: {user['role']}")
    print(f"  Active: {user['is_active']}")
    print(f"  Password Hash: {user['password_hash'][:50]}...")
    
    # Test password verification
    test_password = "HR@123"
    stored_hash = user['password_hash']
    
    # Check if it's bcrypt hash
    if stored_hash.startswith('$2b$'):
        is_valid = bcrypt.checkpw(test_password.encode('utf-8'), stored_hash.encode('utf-8'))
        print(f"\n  Password 'HR@123' verification: {'[OK] VALID' if is_valid else '[FAIL] INVALID'}")
    else:
        print(f"\n  [WARNING] Password is not bcrypt hashed!")
        print(f"  Stored password: {stored_hash}")
else:
    print("[FAIL] User 'hr1' not found in database!")
    print("\nLet me check all HR users:")
    cursor.execute("SELECT employee_id, username, role FROM users WHERE role = 'HR'")
    hr_users = cursor.fetchall()
    if hr_users:
        for u in hr_users:
            print(f"  - {u['username']} ({u['employee_id']}) - Role: {u['role']}")
    else:
        print("  No HR users found!")

conn.close()
