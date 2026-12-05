from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
from app.db import query_all, query_one

router = APIRouter(prefix="/api/auth", tags=["auth"])

class LoginRequest(BaseModel):
    username: str
    password: str

@router.get("/users")
def get_active_users():
    """Retrieve all active users for the login dropdown."""
    sql = """
        SELECT UserID, First_Name, Last_Name, Position, [Group], Status
        FROM tbl_Users
        WHERE Status = 'Active'
        ORDER BY First_Name ASC
    """
    users = query_all(sql)
    return {"users": users}

@router.post("/login")
def login(req: LoginRequest):
    """Authenticate user with First_Name as username and Password."""
    sql = """
        SELECT UserID, First_Name, Last_Name, Position, [Group], Status, Password
        FROM tbl_Users
        WHERE Status = 'Active' AND LOWER(RTRIM(LTRIM(First_Name))) = LOWER(RTRIM(LTRIM(?)))
    """
    user = query_one(sql, [req.username.strip()])
    if not user:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    
    # Verify password (case-insensitive or exact match per MS Access behavior)
    stored_password = str(user.get("Password") or "").strip()
    provided_password = str(req.password).strip()
    
    if stored_password != provided_password:
        raise HTTPException(status_code=401, detail="Incorrect password")
    
    # Return user details (omit password)
    user_data = {
        "userId": user["UserID"],
        "firstName": user["First_Name"],
        "lastName": user["Last_Name"],
        "displayName": f"{user['First_Name']} {user['Last_Name'] or ''}".strip(),
        "position": user.get("Position"),
        "group": user.get("Group"),
        "status": user.get("Status")
    }
    return {
        "success": True,
        "message": "Login successful",
        "user": user_data
    }
