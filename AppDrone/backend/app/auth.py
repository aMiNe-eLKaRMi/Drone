from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from . import schemas as S
from .config import settings
from .database import get_db
from .models import ActionToken, AuthSession, User, now
from .presentation import user_data
from .security import (
    administrator,
    bearer,
    current_user,
    digest,
    hasher,
    new_action_token,
    new_session,
    rate_limit,
    revoke_sessions,
    verify_password,
)
from .services import audit, send_link

router = APIRouter(prefix="/auth", tags=["Authentification"])


@router.post("/login")
def login(payload: S.Login, request: Request, db: Session = Depends(get_db)):
    rate_limit(db, request, str(payload.email), "login")
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    valid = verify_password(payload.password, user.password_hash if user else None)
    if not valid or not user or not user.active or not user.activated:
        raise HTTPException(
            401, "Email ou mot de passe incorrect, ou compte non activé."
        )
    token = new_session(db, user)
    audit(db, user, "Connexion", "users", user.id)
    db.commit()
    return {"access_token": token, "token_type": "bearer", "user": user_data(user)}


@router.post("/logout")
def logout(
    credentials=Depends(bearer),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    db.execute(
        delete(AuthSession).where(
            AuthSession.token_hash == digest(credentials.credentials)
        )
    )
    db.commit()
    return {"message": "Vous êtes déconnecté."}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_data(user)


@router.patch("/me")
def profile(
    payload: S.ProfileInput,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    user.name, user.phone = payload.name, payload.phone
    audit(db, user, "Profil mis à jour", "users", user.id)
    db.commit()
    return user_data(user)


@router.post("/change-password")
def change_password(
    payload: S.PasswordInput,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(400, "Le mot de passe actuel est incorrect.")
    user.password_hash = hasher.hash(payload.new_password)
    revoke_sessions(db, user.id)
    audit(db, user, "Mot de passe modifié", "users", user.id)
    db.commit()
    return {"message": "Mot de passe modifié. Veuillez vous reconnecter."}


def consume_token(db: Session, payload: S.Activate, purpose: str):
    action = db.scalar(
        select(ActionToken)
        .where(
            ActionToken.token_hash == digest(payload.token),
            ActionToken.purpose == purpose,
            ActionToken.used_at.is_(None),
            ActionToken.expires_at > now(),
        )
        .with_for_update()
    )
    if not action:
        raise HTTPException(
            400,
            "Ce lien est expiré, déjà utilisé ou invalide. Demandez une nouvelle invitation.",
        )
    user = db.get(User, action.user_id)
    if not user.active or (purpose == "activation" and user.activated):
        raise HTTPException(400, "Ce compte ne peut pas être activé avec ce lien.")
    user.password_hash = hasher.hash(payload.password)
    user.activated = True
    action.used_at = now()
    action.development_token = None
    revoke_sessions(db, user.id)
    # Changing a password invalidates every outstanding reset/activation link.
    for other in db.scalars(
        select(ActionToken).where(
            ActionToken.user_id == user.id, ActionToken.used_at.is_(None)
        )
    ):
        other.used_at = now()
        other.development_token = None
    audit(
        db,
        user,
        "Compte activé" if purpose == "activation" else "Mot de passe réinitialisé",
        "users",
        user.id,
    )
    db.commit()
    return {"message": "Votre mot de passe est enregistré. Vous pouvez vous connecter."}


@router.post("/activate")
def activate(payload: S.Activate, request: Request, db: Session = Depends(get_db)):
    rate_limit(
        db,
        request,
        request.client.host if request.client else "unknown",
        "activation",
        20,
    )
    return consume_token(db, payload, "activation")


@router.post("/reset-request")
def reset_request(
    payload: S.EmailInput, request: Request, db: Session = Depends(get_db)
):
    rate_limit(db, request, str(payload.email), "reset", 5)
    user = db.scalar(
        select(User).where(
            User.email == str(payload.email).lower(),
            User.active.is_(True),
            User.activated.is_(True),
        )
    )
    if user:
        link = new_action_token(db, user, "reset")
        db.commit()
        send_link(user.email, link, "reset")
    return {
        "message": "Si ce compte est actif, un lien de réinitialisation a été préparé. En développement, contactez l’administrateur."
    }


@router.post("/reset")
def reset(payload: S.Activate, request: Request, db: Session = Depends(get_db)):
    rate_limit(
        db,
        request,
        request.client.host if request.client else "unknown",
        "reset-consume",
        20,
    )
    return consume_token(db, payload, "reset")


@router.get("/development-links")
def development_links(
    user: User = Depends(administrator), db: Session = Depends(get_db)
):
    if settings.environment != "development":
        raise HTTPException(404, "Ressource introuvable.")
    links = db.scalars(
        select(ActionToken)
        .where(
            ActionToken.used_at.is_(None),
            ActionToken.expires_at > now(),
            ActionToken.development_token.is_not(None),
        )
        .order_by(ActionToken.created_at.desc())
    )
    return [
        dict(
            id=t.id,
            email=db.get(User, t.user_id).email,
            purpose=t.purpose,
            expires_at=t.expires_at,
            link=f"{settings.frontend_url}/{'activer' if t.purpose == 'activation' else 'reinitialiser'}?token={t.development_token}",
        )
        for t in links
    ]
