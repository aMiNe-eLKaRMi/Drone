"""Persistent encrypted outbox. No message body, activation URL or SMTP secret is logged."""

import base64
import hashlib
import hmac
import logging
import smtplib
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import urlparse, parse_qs
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from .config import settings
from .database import SessionLocal
from .models import ActionToken, EmailDelivery, User, now
from .security import digest

logger = logging.getLogger(__name__)


def cipher():
    key = hmac.new(
        settings.secret_key.encode(), b"residia-email-outbox-v1", hashlib.sha256
    ).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def attempt_delivery(db, job):
    if job.status == "sent":
        return True
    token = db.get(ActionToken, job.action_token_id) if job.action_token_id else None
    if (
        token is None
        or token.used_at
        or token.expires_at <= now()
        or not job.user.active
    ):
        job.status = "expired"
        job.last_error_code = "LINK_EXPIRED_OR_REVOKED"
        job.encrypted_link = ""
        return False
    job.attempts += 1
    error = ""
    try:
        if not settings.smtp_host:
            error = "SMTP_NOT_CONFIGURED"
        else:
            link = cipher().decrypt(job.encrypted_link.encode()).decode()
            message = EmailMessage()
            message["Subject"] = (
                "Résidia — Activez votre compte"
                if job.purpose == "activation"
                else "Résidia — Nouveau mot de passe"
            )
            message["From"] = settings.smtp_from
            message["To"] = job.user.email
            message.set_content(
                f"Bonjour,\n\nChoisissez votre mot de passe :\n{link}\n\nCe lien est personnel, temporaire et à usage unique.\nL’équipe Résidia"
            )
            with smtplib.SMTP(
                settings.smtp_host, settings.smtp_port, timeout=10
            ) as smtp:
                if settings.smtp_starttls:
                    smtp.starttls()
                if settings.smtp_username:
                    smtp.login(settings.smtp_username, settings.smtp_password)
                refused = smtp.send_message(message)
                if refused:
                    error = "SMTP_RECIPIENT_REFUSED"
    except InvalidToken:
        error = "OUTBOX_KEY_INVALID"
    except smtplib.SMTPAuthenticationError:
        error = "SMTP_AUTH_FAILED"
    except smtplib.SMTPException:
        error = "SMTP_DELIVERY_FAILED"
    except OSError:
        error = "SMTP_CONNECTION_FAILED"
    if error:
        job.status = "failed"
        job.last_error_code = error
        job.next_attempt_at = now() + timedelta(
            minutes=min(1440, 5 * 2 ** min(job.attempts, 8))
        )
        logger.warning("email_delivery_failed job_id=%s code=%s", job.id, error)
        return False
    job.status = "sent"
    job.sent_at = now()
    job.last_error_code = ""
    job.encrypted_link = ""
    return True


def enqueue_link(email, link, purpose):
    raw = parse_qs(urlparse(link).query).get("token", [""])[0]
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        token = db.scalar(
            select(ActionToken).where(ActionToken.token_hash == digest(raw))
        )
        job = EmailDelivery(
            user_id=user.id,
            action_token_id=token.id,
            purpose=purpose,
            encrypted_link=cipher().encrypt(link.encode()).decode(),
        )
        db.add(job)
        db.flush()
        delivered = attempt_delivery(db, job)
        db.commit()
        return delivered


def retry_pending(limit=20):
    count = 0
    # One transaction per delivery allows independent retries and avoids a long global lock.
    for _ in range(limit):
        with SessionLocal() as db:
            job = db.scalar(
                select(EmailDelivery)
                .where(
                    EmailDelivery.status.in_({"pending", "failed"}),
                    EmailDelivery.next_attempt_at <= now(),
                )
                .order_by(EmailDelivery.created_at)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if not job:
                break
            attempt_delivery(db, job)
            db.commit()
            count += 1
    return count


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Reprendre les emails en attente sans exposer les liens."
    )
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    print(f"Envois examinés : {retry_pending(max(1,min(args.limit,100)))}")
