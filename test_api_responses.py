"""Test actual API responses to debug dropdown data"""
import urllib.request
import urllib.error
import json

BASE = 'http://localhost:5000'

# Login - handle error response to see what's failing
login_data = json.dumps({'username': 'admin', 'password': 'admin123'}).encode()
req = urllib.request.Request(f'{BASE}/api/login', data=login_data, headers={'Content-Type': 'application/json'})
try:
    resp = urllib.request.urlopen(req)
    data = json.loads(resp.read())
    token = data.get('access_token')
    print(f"Login succeeded: {json.dumps(data, default=str)[:200]}")
except urllib.error.HTTPError as e:
    body = e.read().decode()
    print(f"Login FAILED: {e.code} - {body}")
    # Try force login
    login_data = json.dumps({'username': 'admin', 'password': 'admin123', 'force_login': True}).encode()
    req = urllib.request.Request(f'{BASE}/api/login', data=login_data, headers={'Content-Type': 'application/json'})
    try:
        resp = urllib.request.urlopen(req)
        data = json.loads(resp.read())
        token = data.get('access_token')
        print(f"Force login succeeded: token={token[:20] if token else 'NONE'}")
    except urllib.error.HTTPError as e2:
        body2 = e2.read().decode()
        print(f"Force login also FAILED: {e2.code} - {body2}")
        exit(1)

headers = {'Authorization': f'Bearer {token}'}

# Test all lookup endpoints
endpoints = [
    '/api/hr/lookup/sections',
    '/api/hr/lookup/grades', 
    '/api/hr/lookup/levels',
    '/api/hr/lookup/categories',
    '/api/hr/lookup/job-roles',
    '/api/hr/lookup/relation-types',
    '/api/hr/lookup/marital-status',
    '/api/hr/lookup/blood-groups',
    '/api/hr/master/departments',
    '/api/hr/master/divisions',
    '/api/hr/master/designations',
    '/api/hr/master/branches',
]

for ep in endpoints:
    try:
        req = urllib.request.Request(f'{BASE}{ep}', headers=headers)
        resp = urllib.request.urlopen(req)
        data = json.loads(resp.read())
        print(f"\n{'='*60}")
        print(f"GET {ep}")
        print(f"Response: {json.dumps(data, indent=2, default=str)[:500]}")
    except Exception as e:
        print(f"\nERROR {ep}: {e}")
