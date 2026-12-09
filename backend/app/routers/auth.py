from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.users import User
from app.auth import verify_password, create_access_token, get_current_user, hash_password
from app.permissions import effective_permissions

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str
    pin: Optional[str] = None   # 2FA: segundo PIN para administradores


class SelfPassword(BaseModel):
    current_password: str
    new_password: str


class SecurityPinIn(BaseModel):
    current_password: str
    pin: str


def _is_admin(user: User) -> bool:
    """Administrador = admin principal o rol admin/administrador."""
    return bool(user.is_primary_admin) or (user.role or "").strip().lower() in ("admin", "administrador")


def _validate_pin(pin: str) -> str:
    pin = (pin or "").strip()
    if not pin.isdigit() or not (4 <= len(pin) <= 8):
        raise HTTPException(400, "El PIN debe tener entre 4 y 8 dígitos numéricos.")
    return pin


def _user_payload(user: User, db: Session) -> dict:
    return {
        "id":               user.id,
        "username":         user.username,
        "name":             user.name or user.username,
        "role":             user.role,
        "branch":           user.branch or None,
        "is_primary_admin": bool(user.is_primary_admin),
        "is_admin":         _is_admin(user),
        "has_security_pin": bool(user.security_pin_hash),
        "permissions":      effective_permissions(user, db),
    }


# ── POST /auth/login ─────────────────────────────────────────────
@router.post("/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(
        User.username == req.username,
        User.active == True,
    ).first()

    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")

    # ── Doble verificación (2FA) para administradores ──
    if _is_admin(user):
        has_pin = bool(user.security_pin_hash)
        if not req.pin:
            # Contraseña OK: ahora pedimos el PIN (o su creación si aún no tiene).
            return {"requires_pin": True, "pin_set": has_pin}
        if has_pin:
            if not verify_password(req.pin, user.security_pin_hash):
                raise HTTPException(status_code=401, detail="PIN de seguridad incorrecto")
        else:
            # Primera vez: el PIN ingresado queda registrado como su PIN.
            user.security_pin_hash = hash_password(_validate_pin(req.pin))

    user.last_login_at = datetime.utcnow()
    db.commit()

    token = create_access_token({"sub": user.username, "role": user.role})
    return {
        "access_token": token,
        "token_type":   "bearer",
        "user":         _user_payload(user, db),
    }


# ── GET /auth/me ─────────────────────────────────────────────────
@router.get("/me")
def me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _user_payload(current_user, db)


# ── PUT /auth/me/password — cambiar mi propia contraseña ─────────
@router.put("/me/password")
def change_my_password(data: SelfPassword, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(data.current_password, current_user.password_hash):
        raise HTTPException(400, "La contraseña actual es incorrecta.")
    if not data.new_password or len(data.new_password) < 4:
        raise HTTPException(400, "La nueva contraseña es demasiado corta.")
    current_user.password_hash = hash_password(data.new_password)
    db.commit()
    return {"ok": True}


# ── PUT /auth/me/security-pin — crear o cambiar mi PIN de seguridad (2FA) ──
@router.put("/me/security-pin")
def set_my_security_pin(data: SecurityPinIn, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not _is_admin(current_user):
        raise HTTPException(403, "La doble verificación es solo para administradores.")
    if not verify_password(data.current_password, current_user.password_hash):
        raise HTTPException(400, "La contraseña actual es incorrecta.")
    current_user.security_pin_hash = hash_password(_validate_pin(data.pin))
    db.commit()
    return {"ok": True}
