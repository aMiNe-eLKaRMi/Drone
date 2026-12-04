import hashlib
import hmac
import secrets
from datetime import timedelta
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy import delete, select, func
from sqlalchemy.orm import Session
from .config import settings
from .database import get_db
from .models import ActionToken, AuthSession, LoginAttempt, User, now

hasher = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)
DUMMY_HASH = hasher.hash("constant-timing-dummy-password")


def digest(token: str) -> str:
    return hmac.new(
        settings.secret_key.encode(), token.encode(), hashlib.sha256
    ).hexdigest()


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        valid = hasher.verify(password, hashed or DUMMY_HASH)
        return valid and hashed is not None
    except Exception:
        return False


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(
            401, "Veuillez vous connecter.", headers={"WWW-Authenticate": "Bearer"}
        )
    auth = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == digest(credentials.credentials),
            AuthSession.expires_at > now(),
        )
    )
    user = db.get(User, auth.user_id) if auth else None
    if not user or not user.active or not user.activated:
        raise HTTPException(
            401, "Session expirée ou compte désactivé. Reconnectez-vous."
        )
    return user


def administrator(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Cette action est réservée à l’administrateur.")
    return user


def new_session(db: Session, user: User):
    token = secrets.token_urlsafe(48)
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=digest(token),
            expires_at=now() + timedelta(hours=settings.session_hours),
        )
    )
    return token


def revoke_sessions(db: Session, user_id: int):
    db.execute(delete(AuthSession).where(AuthSession.user_id == user_id))


def new_action_token(db: Session, user: User, purpose: str):
    for old in db.scalars(
        select(ActionToken).where(
            ActionToken.user_id == user.id,
            ActionToken.purpose == purpose,
            ActionToken.used_at.is_(None),
        )
    ):
        old.used_at = now()
        old.development_token = None
    token = secrets.token_urlsafe(40)
    db.add(
        ActionToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=digest(token),
            expires_at=now()
            + timedelta(
                hours=settings.invitation_hours if purpose == "activation" else 1
            ),
            development_token=token if settings.environment == "development" else None,
        )
    )
    route = "activer" if purpose == "activation" else "reinitialiser"
    return f"{settings.frontend_url}/{route}?token={token}"


def rate_limit(
    db: Session, request: Request, identifier: str, action: str, limit: int = 10
):
    key = digest(f"{action}:{identifier.lower()}")
    ip_key = digest(
        f"{action}:ip:{request.client.host if request.client else 'unknown'}"
    )
    cutoff = now() - timedelta(minutes=15)
    db.execute(delete(LoginAttempt).where(LoginAttempt.created_at < cutoff))
    for k, threshold in ((key, limit), (ip_key, limit * 10)):
        count = db.scalar(
            select(func.count()).select_from(LoginAttempt).where(LoginAttempt.key == k)
        )
        if count >= threshold:
            db.commit()
            raise HTTPException(429, "Trop de tentatives. Réessayez dans 15 minutes.")
    db.add_all([LoginAttempt(key=key), LoginAttempt(key=ip_key)])
    db.commit()
