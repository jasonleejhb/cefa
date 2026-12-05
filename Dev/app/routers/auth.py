import base64
import hashlib
import hmac
import json
import secrets
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from app.db import query_all, query_one

router = APIRouter(prefix="/api/auth", tags=["auth"])

SECRET_KEY = "CEFA_Serenity_2026_Secure_Key_App"
_OTP_LOCK = threading.Lock()
_OTP_STORE: dict = {}
_OTP_TTL_SECONDS = 600  # 10 minutes
_OTP_MAX_ATTEMPTS = 5


class RequestOtpPayload(BaseModel):
    email: str


class VerifyOtpPayload(BaseModel):
    email: str
    otp: str
    keep_signed_in: bool = False


def create_session_token(user_data: dict, ttl_seconds: int = 8 * 3600) -> str:
    """Create a tamper-proof HMAC-SHA256 session token."""
    payload = {
        "user_id": user_data.get("userId"),
        "name": user_data.get("firstName"),
        "email": user_data.get("email"),
        "position": user_data.get("position"),
        "group": user_data.get("group"),
        "exp": int(time.time()) + int(ttl_seconds),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("utf-8").rstrip("=")
    signature = hmac.new(SECRET_KEY.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{signature}"


def verify_session_token(token: str):
    """Verify session token signature and expiration."""
    if not token or "." not in token:
        return None
    try:
        payload_b64, signature = token.split(".", 1)
        expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            return None
        padding = 4 - (len(payload_b64) % 4)
        if padding != 4:
            payload_b64 += "=" * padding
        payload_bytes = base64.urlsafe_b64decode(payload_b64.encode("utf-8"))
        payload = json.loads(payload_bytes.decode("utf-8"))
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None


def _send_otp_email(to_email: str, otp_code: str, user_name: str = "") -> None:
    cfg = query_one("SELECT TOP 1 EmailAddress, EmailPass, EmailServer FROM dbo.tbl_Emailer")
    if not cfg or not cfg.get("EmailAddress") or not cfg.get("EmailPass") or not cfg.get("EmailServer"):
        raise HTTPException(status_code=500, detail="Emailer configuration is missing in tbl_Emailer.")

    sender = str(cfg["EmailAddress"]).strip()
    password = str(cfg["EmailPass"]).strip()
    server_host = str(cfg["EmailServer"]).strip()

    msg = EmailMessage()
    msg["Subject"] = "CEFA Serenity 2.0 - Your Login OTP"
    msg["From"] = f"CEFA Serenity 2.0 <{sender}>"
    msg["To"] = to_email

    greeting = f"Hi {user_name}," if user_name else "Hello,"
    msg.set_content(
        f"{greeting}\n\n"
        f"Your one-time password (OTP) to sign in to CEFA Serenity 2.0 is:\n\n"
        f"    {otp_code}\n\n"
        f"This code expires in 10 minutes.\n"
        f"If you did not request this code, please ignore this email.\n"
    )
    msg.add_alternative(
        f"""
        <div style="font-family: Segoe UI, Arial, sans-serif; color: #1e293b; max-width: 480px; padding: 20px; border: 1px solid #e2e8f0; border-radius: 10px;">
          <h2 style="margin: 0 0 12px; color: #C61317;">CEFA Serenity 2.0</h2>
          <p style="margin: 0 0 12px;">{greeting}</p>
          <p style="margin: 0 0 16px;">Your one-time password (OTP) to sign in is:</p>
          <div style="font-size: 28px; font-weight: 800; letter-spacing: 6px; color: #C61317; background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 14px; text-align: center; margin-bottom: 16px;">
            {otp_code}
          </div>
          <p style="margin: 0; font-size: 12px; color: #64748b;">This code expires in 10 minutes. If you did not request this, please ignore this email.</p>
        </div>
        """,
        subtype="html",
    )

    ctx = ssl.create_default_context()
    try:
        with smtplib.SMTP(server_host, 587, timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls(context=ctx)
            smtp.ehlo()
            smtp.login(sender, password)
            smtp.send_message(msg)
    except Exception:
        with smtplib.SMTP_SSL(server_host, 465, timeout=15, context=ctx) as smtp:
            smtp.login(sender, password)
            smtp.send_message(msg)


@router.get("/users")
def get_active_users():
    """Retrieve all active users."""
    sql = """
        SELECT UserID, First_Name, Last_Name, Email, Position, [Group], Status
        FROM tbl_Users
        WHERE LOWER(LTRIM(RTRIM(ISNULL(Status, '')))) = 'active'
        ORDER BY First_Name ASC
    """
    users = query_all(sql)
    return {"users": users}


@router.post("/request-otp")
def request_otp(req: RequestOtpPayload):
    """Verify email exists in tbl_Users.Email and Status is active, then send 6-digit OTP."""
    email = (req.email or "").strip()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    user = query_one(
        """
        SELECT TOP 1 UserID, First_Name, Last_Name, Email, Position, [Group], Status
        FROM dbo.tbl_Users
        WHERE LOWER(LTRIM(RTRIM(ISNULL(Email, '')))) = LOWER(?)
        ORDER BY CASE WHEN LOWER(LTRIM(RTRIM(ISNULL(Status, '')))) = 'active' THEN 0 ELSE 1 END, UserID ASC
        """,
        [email],
    )

    if not user:
        raise HTTPException(status_code=404, detail="Email address not found in tbl_Users.")

    status_val = str(user.get("Status") or "").strip().lower()
    if status_val != "active":
        raise HTTPException(status_code=403, detail="This user account is not active.")

    otp_code = f"{secrets.randbelow(900000) + 100000:06d}"
    key = email.lower()
    with _OTP_LOCK:
        _OTP_STORE[key] = {
            "otp": otp_code,
            "expires_at": time.time() + _OTP_TTL_SECONDS,
            "attempts": 0,
            "user": user,
        }

    try:
        _send_otp_email(email, otp_code, user.get("First_Name") or "")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send OTP email: {str(e)}")

    return {
        "status": "success",
        "message": f"An OTP has been sent to {email}.",
    }


@router.post("/verify-otp")
def verify_otp(req: VerifyOtpPayload, response: Response):
    """Verify OTP and issue a session token (4-hour persistent if keep_signed_in is checked)."""
    email = (req.email or "").strip().lower()
    otp = (req.otp or "").strip()
    if not email or not otp:
        raise HTTPException(status_code=400, detail="Email and OTP are required.")

    with _OTP_LOCK:
        entry = _OTP_STORE.get(email)
        if not entry:
            raise HTTPException(status_code=401, detail="No active OTP found. Please request a new OTP.")
        if time.time() > entry["expires_at"]:
            _OTP_STORE.pop(email, None)
            raise HTTPException(status_code=401, detail="OTP has expired. Please request a new OTP.")
        if entry["attempts"] >= _OTP_MAX_ATTEMPTS:
            _OTP_STORE.pop(email, None)
            raise HTTPException(status_code=429, detail="Too many failed attempts. Please request a new OTP.")
        if not secrets.compare_digest(entry["otp"], otp):
            entry["attempts"] += 1
            raise HTTPException(status_code=401, detail="Invalid OTP code. Please try again.")
        user = entry["user"]
        _OTP_STORE.pop(email, None)

    user_data = {
        "userId": user["UserID"],
        "firstName": user["First_Name"],
        "lastName": user.get("Last_Name"),
        "email": user.get("Email"),
        "displayName": f"{user['First_Name']} {user.get('Last_Name') or ''}".strip(),
        "position": user.get("Position"),
        "group": user.get("Group"),
        "status": user.get("Status"),
    }

    four_hours = 4 * 3600
    ttl_seconds = four_hours if req.keep_signed_in else (8 * 3600)
    token = create_session_token(user_data, ttl_seconds=ttl_seconds)

    cookie_kwargs = {
        "key": "session_token",
        "value": token,
        "httponly": True,
        "samesite": "lax",
    }
    if req.keep_signed_in:
        cookie_kwargs["max_age"] = four_hours
    response.set_cookie(**cookie_kwargs)

    return {
        "success": True,
        "status": "success",
        "token": token,
        "user": user_data,
        "keep_signed_in": bool(req.keep_signed_in),
        "expires_in": ttl_seconds,
    }


@router.get("/me")
def get_me(request: Request):
    """Validate current session token."""
    auth_header = request.headers.get("Authorization", "")
    token = ""
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
    elif "session_token" in request.cookies:
        token = request.cookies.get("session_token", "")
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return {"user": payload}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("session_token")
    return {"success": True}
