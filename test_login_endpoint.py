"""Test login endpoint directly"""
import requests
import json

API_URL = "http://localhost:5000"

print("=== Testing Login Endpoint ===\n")

# Test 1: OPTIONS request (CORS preflight)
print("1. Testing OPTIONS request (CORS preflight)...")
try:
    response = requests.options(f"{API_URL}/api/login")
    print(f"   Status: {response.status_code}")
    print(f"   Headers: {dict(response.headers)}")
    print()
except Exception as e:
    print(f"   [FAIL] {e}\n")

# Test 2: POST request with credentials
print("2. Testing POST request with hr1/HR@123...")
try:
    response = requests.post(
        f"{API_URL}/api/login",
        json={
            "username": "hr1",
            "password": "HR@123",
            "force_login": False
        },
        headers={"Content-Type": "application/json"}
    )
    print(f"   Status: {response.status_code}")
    print(f"   Response: {response.text[:200]}")
    
    if response.status_code == 200:
        data = response.json()
        print(f"\n   [OK] Login successful!")
        print(f"   User: {data.get('user', {}).get('name')}")
        print(f"   Role: {data.get('user', {}).get('role')}")
        print(f"   Token: {data.get('token', '')[:50]}...")
    else:
        print(f"\n   [FAIL] Login failed: {response.text}")
except Exception as e:
    print(f"   [FAIL] {e}")

print("\n" + "="*50)
