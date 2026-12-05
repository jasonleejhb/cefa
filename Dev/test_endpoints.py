import urllib.request, json

base = 'http://localhost:8052'

endpoints = [
    ('GET', '/health', None),
    ('GET', '/', None),
    ('GET', '/api/auth/users', None),
    ('POST', '/api/auth/login', {'username': 'Admin', 'password': 'letmeout'}),
    ('GET', '/api/dashboard/stats', None),
    ('GET', '/api/intakes?category=saw&limit=5', None),
    ('GET', '/api/intakes?category=sawnqf5&limit=5', None),
    ('GET', '/api/intakes?category=cycw&limit=5', None),
    ('GET', '/api/intakes?category=commdev&limit=5', None),
    ('GET', '/api/assessments?category=saw&limit=5', None),
    ('GET', '/api/assessments?category=sawnqf5&limit=5', None),
    ('GET', '/api/assessments?category=cycw&limit=5', None),
    ('GET', '/api/assessments?category=commdev&limit=5', None),
    ('GET', '/api/invoicing?limit=5', None),
    ('GET', '/api/learners?limit=5', None),
]

all_pass = True
for method, path, data in endpoints:
    url = f"{base}{path}"
    try:
        req = urllib.request.Request(url, method=method)
        if data:
            req.add_header('Content-Type', 'application/json')
            body = json.dumps(data).encode('utf-8')
            resp = urllib.request.urlopen(req, data=body, timeout=5)
        else:
            resp = urllib.request.urlopen(req, timeout=5)
        
        status = resp.status
        content = resp.read()
        print(f"[PASS] {method} {path} -> {status} ({len(content)} bytes)")
    except Exception as e:
        all_pass = False
        print(f"[FAIL] {method} {path} -> {e}")

if all_pass:
    print("\nALL ENDPOINTS PASSED SUCCESSFULLY!")
else:
    print("\nSOME ENDPOINTS FAILED.")
