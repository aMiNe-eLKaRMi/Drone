"""Create the initial production administrator without a password in shell history."""

import getpass
from email_validator import validate_email
from sqlalchemy import select
from .database import SessionLocal
from .models import User
from .security import hasher

if __name__ == "__main__":
    email = validate_email(
        input("Email administrateur : ").strip(), check_deliverability=False
    ).normalized.lower()
    name = input("Nom complet : ").strip()
    password = getpass.getpass("Mot de passe (12 caractères minimum) : ")
    if len(password) < 12 or len(password) > 128 or len(name) < 2:
        raise SystemExit("Nom ou mot de passe invalide.")
    if password != getpass.getpass("Confirmer le mot de passe : "):
        raise SystemExit("Les mots de passe ne correspondent pas.")
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == email)):
            raise SystemExit("Cet email existe déjà.")
        db.add(
            User(
                email=email,
                name=name,
                role="admin",
                password_hash=hasher.hash(password),
                activated=True,
            )
        )
        db.commit()
    print("Administrateur créé.")
