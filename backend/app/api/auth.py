"""Supabase handles passwords and confirmation links. PaySplit owns local records."""
import re
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.database import get_db
from app.models import Profile, Wallet

router = APIRouter(prefix="/auth", tags=["Authentication"])
bearer = HTTPBearer(auto_error=False)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: SecretStr


class Refresh(BaseModel):
    refresh_token: SecretStr


def call(path, payload=None, token=None, *, method=None):
    base = settings.SUPABASE_URL.rstrip("/")
    key = settings.SUPABASE_PUBLISHABLE_KEY
    if not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", base) or not key.startswith("sb_publishable_"):
        raise HTTPException(503, "Check Supabase Auth configuration")
    headers = {"apikey": key}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        result = httpx.request(method or ("GET" if payload is None else "POST"),
                               base + "/auth/v1/" + path, headers=headers,
                               json=payload, timeout=12, follow_redirects=False)
        if result.status_code == 429:
            raise HTTPException(429, "Please try again later")
        if result.status_code >= 500:
            raise HTTPException(503, "Authentication unavailable")
        if not result.is_success:
            if path == "signup":
                raise HTTPException(400, "Registration failed. Check email and password requirements.")
            raise HTTPException(401, "Check credentials, email confirmation or session")
        if path.startswith("logout") or path == "recover":
            return {}
        data = result.json()
        if isinstance(data, dict):
            return data
    except (httpx.HTTPError, ValueError):
        pass
    raise HTTPException(502, "Invalid or unavailable authentication service")


def access_token(auth: HTTPAuthorizationCredentials = Depends(bearer)):
    if not auth:
        raise HTTPException(401, "Bearer token required")
    return auth.credentials


def confirmed_user(token: str = Depends(access_token)):
    user = call("user", token=token)
    try:
        uid = UUID(user["id"])
    except (ValueError, TypeError, KeyError, AttributeError):
        raise HTTPException(401, "Invalid user") from None
    if not user.get("email_confirmed_at") or not user.get("email") or user.get("is_anonymous"):
        raise HTTPException(403, "Confirm your email first")
    return uid, user["email"]


def initialize(db, identity):
    uid, email = identity
    profile = db.get(Profile, uid)
    if profile is None:
        try:
            db.add(Profile(id=uid, email=email, is_active=True))
            db.flush()
            db.add(Wallet(user_id=uid, name="Main", currency="NGN", is_active=True))
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.get(Profile, uid) is None:
                raise HTTPException(409, "Profile creation failed") from None
        profile = db.get(Profile, uid)
    if not profile or not profile.is_active:
        raise HTTPException(403, "Profile unavailable")
    return {"id": str(uid), "email": email}


@router.post("/register", status_code=202)
def register(body: Credentials):
    password = body.password.get_secret_value()
    if not 8 <= len(password) <= 256:
        raise HTTPException(400, "Use 8 to 256 characters")
    call("signup", {"email": body.email, "password": password})
    return {"message": "Check your email for a confirmation link, then sign in."}


def session(grant, payload, db, response):
    data = call("token?grant_type=" + grant, payload)
    if not all(isinstance(data.get(k), str) and data[k] for k in ("access_token", "refresh_token")):
        raise HTTPException(502, "Incomplete session")
    user = initialize(db, confirmed_user(data["access_token"]))
    response.headers["Cache-Control"] = "no-store"
    return {"user": user, **{k: data.get(k) for k in
                            ("access_token", "refresh_token", "expires_in", "token_type")}}


@router.post("/login")
def login(body: Credentials, response: Response, db=Depends(get_db)):
    return session("password", {"email": body.email, "password": body.password.get_secret_value()},
                   db, response)


@router.post("/refresh")
def refresh(body: Refresh, response: Response, db=Depends(get_db)):
    return session("refresh_token", {"refresh_token": body.refresh_token.get_secret_value()},
                   db, response)


@router.get("/me")
def me(response: Response, identity=Depends(confirmed_user), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    data = initialize(db, identity)
    profile = db.get(Profile, identity[0])
    return dict(**data, role="admin" if is_staff(profile) else "user",
                first_name=profile.first_name, last_name=profile.last_name,
                phone=profile.phone_number, member_since=profile.created_at)


def is_staff(profile):
    return bool(profile and profile.is_active and profile.is_admin and
                str(profile.id) in {s.strip() for s in settings.ADMIN_USER_IDS.split(",")})


@router.post("/logout", status_code=204)
def logout(token=Depends(access_token)):
    call("logout?scope=local", {}, token)
    return Response(status_code=204)


class RecoveryEmail(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ResetPassword(RecoveryEmail):
    code: SecretStr
    password: SecretStr
    confirmPassword: SecretStr


@router.post("/forgot-password", status_code=202)
def forgot_password(body: RecoveryEmail, response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        call("recover", {"email": body.email})
    except HTTPException as error:
        if error.status_code != 401:
            raise
    return {"message": "If this email has an account, check your inbox for a recovery code."}


@router.post("/reset-password")
def reset_password(body: ResetPassword, response: Response):
    response.headers["Cache-Control"] = "no-store"
    password = body.password.get_secret_value()
    code = body.code.get_secret_value()
    if not 8 <= len(password) <= 256 or password != body.confirmPassword.get_secret_value():
        raise HTTPException(400, "Use matching passwords of 8 to 256 characters.")
    if not re.fullmatch(r"[0-9]{6,10}", code):
        raise HTTPException(400, "Enter the full numeric recovery code.")
    try:
        session_data = call("verify", {"email": body.email, "token": code, "type": "recovery"})
    except HTTPException as error:
        if error.status_code == 401:
            raise HTTPException(400, "Invalid or expired code. Request a new code.") from None
        raise
    token = session_data.get("access_token")
    if not isinstance(token, str) or not token:
        raise HTTPException(502, "Recovery session unavailable. Request a new code.")
    try:
        user = session_data.get("user")
        if (not isinstance(user, dict) or not user.get("id") or not isinstance(user.get("email"), str)
                or user["email"].casefold() != body.email.casefold()):
            raise HTTPException(403, "Recovery identity mismatch.")
        updated = call("user", {"password": password}, token=token, method="PUT")
        if updated.get("id") != user["id"]:
            raise HTTPException(502, "Could not confirm the password change.")
    except HTTPException as error:
        if error.status_code == 401:
            raise HTTPException(400, "Password rejected. Request a new code and choose a different password.") from None
        raise
    finally:
        try:
            call("logout?scope=local", {}, token=token)
        except HTTPException:
            pass
    return {"message": "Password updated. Sign in with your new password."}
