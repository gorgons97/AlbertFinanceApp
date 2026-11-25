import os
import secrets
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

security = HTTPBasic()


def get_admin_credentials():
    username = os.environ.get("ADMIN_USERNAME", "admin")
    password = os.environ.get("ADMIN_PASSWORD", "albert_admin_secure_pass")
    return username, password


def require_admin(credentials: HTTPBasicCredentials = Depends(security)):
    admin_user, admin_pass = get_admin_credentials()
    correct_username = secrets.compare_digest(credentials.username.encode("utf8"), admin_user.encode("utf8"))
    correct_password = secrets.compare_digest(credentials.password.encode("utf8"), admin_pass.encode("utf8"))
    if not (correct_username and correct_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenziali amministrative non valide",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username
