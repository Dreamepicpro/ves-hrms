"""End-to-end smoke test of master-data endpoints via HTTP after the migration.

Logs in as admin, then queries the master endpoints to confirm they return
the migrated data (12 departments, 5 categories, 3 divisions, etc.).
"""
import json
import sys
import urllib.request
import urllib.error

BASE = "http://localhost:5000"


class FakeResp:
    def __init__(self, status, body):
        self.status_code = status
        self.text = body
    def json(self):
        return json.loads(self.text)


def _req(method, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return FakeResp(r.status, r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return FakeResp(e.code, e.read().decode("utf-8", "replace"))


def login(username, password):
    r = _req("POST", "/api/login", {"username": username, "password": password})
    if r.status_code != 200:
        print(f"  login {username}: HTTP {r.status_code}: {r.text[:200]}")
        return None
    data = r.json()
    return data.get("access_token") or data.get("token") or data.get("accessToken")


def hit(path, token):
    return _req("GET", path, token=token)


def main():
    print("--- Login ---")
    for user, pwd in [("admin", "admin123"), ("hr_manager", "hr123"), ("admin1", "admin123")]:
        tok = login(user, pwd)
        if tok:
            print(f"  {user}: OK (token len {len(tok)})")
            break
    else:
        print("  no login worked; aborting")
        sys.exit(1)

    for path in [
        "/api/hr/master/departments",
        "/api/hr/master/designations",
        "/api/hr/master/branches",
        "/api/hr/master/divisions",
        "/api/hr/lookup/blood-groups",
        "/api/hr/lookup/departments",
        "/api/hr/lookup/divisions",
        "/api/hr/lookup/designations",
        "/api/hr/employees",
    ]:
        r = hit(path, tok)
        if r.status_code != 200:
            print(f"  {path}: HTTP {r.status_code} -- {r.text[:120]}")
            continue
        body = r.json()
        # Try to count records sensibly
        if isinstance(body, dict):
            for k, v in body.items():
                if isinstance(v, list):
                    print(f"  {path} -> {k}: {len(v)} items; first: {v[0] if v else None}")
                    break
            else:
                print(f"  {path} -> keys={list(body.keys())[:6]}")
        elif isinstance(body, list):
            print(f"  {path}: {len(body)} items; first: {body[0] if body else None}")


if __name__ == "__main__":
    main()
