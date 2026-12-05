import json, base64, hashlib, time, urllib.request, os
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import serialization, hashes
from cryptography import x509
from cryptography.x509.oid import NameOID

DUCKDNS_DOMAIN = "serenitydemo"
FULL_DOMAIN = "cefa.serenitydemo.duckdns.org"
DIRECTORY_URL = "https://acme-v02.api.letsencrypt.org/directory"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CERT_DIR = os.path.join(BASE_DIR, "cert")
TOKEN_FILE = os.path.join(BASE_DIR, "duckdns_token.txt")

# Read token
duckdns_token = "a17259e9-e951-4b32-853a-f88d5eb7cb3d"
if os.path.exists(TOKEN_FILE):
    with open(TOKEN_FILE, "r") as f:
        for line in f:
            clean = line.strip()
            if clean and not clean.startswith("#"):
                duckdns_token = clean
                break

DUCKDNS_TOKEN = duckdns_token

def b64u(b):
    return base64.urlsafe_b64encode(b).decode('utf-8').replace('=', '')

def jws(url, payload, key, nonce, kid=None):
    header = {"alg": "RS256", "url": url, "nonce": nonce}
    if kid:
        header["kid"] = kid
    else:
        pub = key.public_key().public_numbers()
        header["jwk"] = {
            "kty": "RSA",
            "n": b64u(pub.n.to_bytes((pub.n.bit_length() + 7) // 8, 'big')),
            "e": b64u(pub.e.to_bytes((pub.e.bit_length() + 7) // 8, 'big'))
        }
    
    p_b64 = b64u(json.dumps(payload).encode('utf-8')) if payload is not None else ""
    h_b64 = b64u(json.dumps(header).encode('utf-8'))
    sig_input = f"{h_b64}.{p_b64}".encode('utf-8')
    sig = key.sign(sig_input, padding.PKCS1v15(), hashes.SHA256())
    
    return json.dumps({
        "protected": h_b64,
        "payload": p_b64,
        "signature": b64u(sig)
    }).encode('utf-8')

def req(url, payload=None, key=None, nonce_url=None, kid=None):
    if nonce_url:
        res = urllib.request.urlopen(urllib.request.Request(nonce_url, method='HEAD'))
        nonce = res.headers['Replay-Nonce']
    else:
        req_obj = urllib.request.Request(DIRECTORY_URL)
        res = urllib.request.urlopen(req_obj)
        dir_data = json.loads(res.read().decode('utf-8'))
        nonce_res = urllib.request.urlopen(urllib.request.Request(dir_data['newNonce'], method='HEAD'))
        nonce = nonce_res.headers['Replay-Nonce']

    body = jws(url, payload, key, nonce, kid)
    r = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/jose+json'})
    try:
        resp = urllib.request.urlopen(r)
        return json.loads(resp.read().decode('utf-8')), resp.headers
    except urllib.error.HTTPError as e:
        print("HTTP Error Response:", e.read().decode('utf-8'))
        raise e

def main():
    print("=======================================================")
    print(f" Requesting Let's Encrypt Certificate for: {FULL_DOMAIN}")
    print("=======================================================")

    print("1. Generating ACME Account Key...")
    acc_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    # Get Directory
    dir_res = json.loads(urllib.request.urlopen(DIRECTORY_URL).read().decode('utf-8'))
    new_acc_url = dir_res['newAccount']
    new_order_url = dir_res['newOrder']

    # Register Account
    print("2. Registering ACME Account with Let's Encrypt...")
    acc_data, headers = req(new_acc_url, {"termsOfServiceAgreed": True}, acc_key)
    kid = headers['Location']

    # New Order
    print(f"3. Creating Order for {FULL_DOMAIN}...")
    order_payload = {"identifiers": [{"type": "dns", "value": FULL_DOMAIN}]}
    order_data, _ = req(new_order_url, order_payload, acc_key, kid=kid)
    auth_url = order_data['authorizations'][0]
    finalize_url = order_data['finalize']

    # Get Authorization & DNS-01 Challenge
    auth_data, _ = req(auth_url, None, acc_key, kid=kid)
    dns_challenge = [c for c in auth_data['challenges'] if c['type'] == 'dns-01'][0]
    token = dns_challenge['token']
    chall_url = dns_challenge['url']

    # Compute Thumbprint & Key Authorization
    pub_num = acc_key.public_key().public_numbers()
    jwk_dict = {
        "e": b64u(pub_num.e.to_bytes((pub_num.e.bit_length() + 7) // 8, 'big')),
        "kty": "RSA",
        "n": b64u(pub_num.n.to_bytes((pub_num.n.bit_length() + 7) // 8, 'big'))
    }
    jwk_json = json.dumps(jwk_dict, sort_keys=True, separators=(',', ':'))
    thumbprint = b64u(hashlib.sha256(jwk_json.encode('utf-8')).digest())
    key_auth = f"{token}.{thumbprint}"
    txt_val = b64u(hashlib.sha256(key_auth.encode('utf-8')).digest())

    # Set TXT record via DuckDNS API
    print(f"4. Setting TXT record on DuckDNS for {FULL_DOMAIN}...")
    duck_url = f"https://www.duckdns.org/update?domains={DUCKDNS_DOMAIN}&token={DUCKDNS_TOKEN}&txt={txt_val}"
    urllib.request.urlopen(duck_url).read()

    print("5. Waiting 12 seconds for DNS propagation...")
    time.sleep(12)

    # Trigger Validation
    print("6. Notifying Let's Encrypt to validate DNS challenge...")
    req(chall_url, {}, acc_key, kid=kid)

    # Poll Order Status
    print("7. Polling Order Status...")
    for i in range(15):
        time.sleep(3)
        order_data, _ = req(auth_url, None, acc_key, kid=kid)
        status = order_data.get('status')
        print(f"   Auth Status (attempt {i+1}): {status}")
        if status == 'valid':
            break

    # Generate Domain Private Key & CSR
    print("8. Generating Domain Key and CSR...")
    domain_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    csr = x509.CertificateSigningRequestBuilder().subject_name(x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, FULL_DOMAIN),
    ])).sign(domain_key, hashes.SHA256())

    csr_der = csr.public_bytes(serialization.Encoding.DER)
    fin_data, _ = req(finalize_url, {"csr": b64u(csr_der)}, acc_key, kid=kid)

    cert_url = fin_data['certificate']
    print(f"9. Downloading Official Certificate from {cert_url}...")

    cert_req = urllib.request.Request(cert_url)
    cert_pem = urllib.request.urlopen(cert_req).read().decode('utf-8')

    os.makedirs(CERT_DIR, exist_ok=True)

    fullchain_path = os.path.join(CERT_DIR, "fullchain.pem")
    privkey_path = os.path.join(CERT_DIR, "privkey.pem")

    with open(fullchain_path, "w") as f:
        f.write(cert_pem)

    with open(privkey_path, "wb") as f:
        f.write(domain_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption()
        ))

    print("\n=======================================================")
    print("SUCCESS! Official Let's Encrypt Certificate Saved!")
    print(f"Fullchain : {fullchain_path}")
    print(f"Privkey   : {privkey_path}")
    print("=======================================================")

if __name__ == "__main__":
    main()
