"""User profiles, account types and organisations."""

import re

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import CAPABILITIES, api_error, audit, check_password, hash_password
from app.models.tables import Experiment, Invitation, Organisation, Report, User, UserSession, new_id, now

PROVIDERS = {"google.com": "google", "password": "password"}


def profile(user: User) -> dict:
    org = user.organisation
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "photo_url": user.photo_url,
        "job_title": user.job_title,
        "institution": user.institution,
        "location": user.location,
        "bio": user.bio,
        "auth_provider": user.auth_provider,
        "account_type": user.account_type,
        "onboarded": user.onboarded,
        "disabled": user.disabled,
        "created_at": user.created_at,
        "last_login_at": user.last_login_at,
        "organisation": {"id": org.id, "name": org.name, "is_owner": org.owner_id == user.id} if org else None,
        "capabilities": sorted(CAPABILITIES[user.account_type]),
    }


def register_local(db: Session, body) -> User:
    if db.scalar(select(User.id).where(User.email == body.email)):
        raise api_error(409, "account_exists", "An account already uses this email. Sign in instead.")
    first = db.scalar(select(func.count(User.id))) == 0
    uid = new_id()
    # the first person on a fresh install owns it, so every feature is open to them
    user = User(
        id=uid,
        firebase_uid=f"local:{uid}",
        email=body.email,
        full_name=body.full_name,
        auth_provider="password",
        password_hash=hash_password(body.password),
        account_type="administrator" if first else "individual",
        onboarded=first,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise api_error(409, "account_exists", "An account already uses this email. Sign in instead.")
    audit(db, user, "account.created", user.id, provider="built-in")
    return user


def enter_open(db: Session, body) -> User:
    """Demo sign-in: whoever types an email gets that workspace. The password is ignored and never stored."""
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None:
        uid = new_id()
        guess = re.sub(r"[\d._+-]+", " ", body.email.split("@")[0]).strip().title() or body.email.split("@")[0]
        user = User(
            id=uid,
            firebase_uid=f"local:{uid}",
            email=body.email,
            full_name=(body.full_name or guess)[:160],
            auth_provider="password",
            account_type=body.role or "researcher",
            onboarded=False,
        )
        db.add(user)
        db.flush()
        audit(db, user, "account.created", user.id, provider="open sign-in")
    if user.disabled:
        raise api_error(403, "account_disabled", "This account has been disabled. Contact an administrator.")
    if body.role:
        set_role(db, user, body.role)
    user.last_login_at = now()
    return user


def set_role(db: Session, user: User, role: str) -> None:
    """Open sign-in lets people pick any role. No other sign-in mode reaches this."""
    if user.account_type != role:
        if user.organisation:
            leave(db, user)
        user.account_type = role
        audit(db, user, "account.role_chosen", user.id, to=role)


def login_local(db: Session, body) -> User:
    user = db.scalar(select(User).where(User.email == body.email))
    if not check_password(body.password, user.password_hash if user else None):
        raise api_error(401, "wrong_credentials", "That email and password do not match an account.")
    if user.disabled:
        raise api_error(403, "account_disabled", "This account has been disabled. Contact an administrator.")
    user.last_login_at = now()
    return user


def sign_in(db: Session, claims: dict) -> tuple[User, bool]:
    """Create or fetch the profile for verified Firebase claims."""
    firebase_uid, email = claims["uid"], (claims.get("email") or "").strip().lower()
    provider = PROVIDERS.get(claims.get("firebase", {}).get("sign_in_provider"))
    if not provider or not email:
        raise api_error(403, "provider_not_allowed", "Use Google or an email address and password to sign in.")
    if not claims.get("email_verified"):
        raise api_error(403, "email_not_verified", "Confirm your email address first. Check your inbox for the link.")
    user = db.scalar(select(User).where(User.firebase_uid == firebase_uid))
    created = False
    if user is None:
        old = db.scalar(select(User).where(User.email == email))
        if old and old.firebase_uid.startswith("local:") and not old.disabled:
            # a built-in account moves to Firebase once Firebase has verified the same email
            old.firebase_uid, old.password_hash, old.auth_provider = firebase_uid, None, provider
            db.execute(update(UserSession).where(UserSession.user_id == old.id).values(revoked_at=now()))
            audit(db, old, "account.moved_to_firebase", old.id)
            db.flush()
            user = old
        elif old:
            # Same email under another Firebase identity: never merge silently.
            raise api_error(
                409,
                "account_exists",
                "An account with this email already exists. Sign in the way you did before, then add this method in Settings.",
            )
    if user is None:
        user = User(
            firebase_uid=firebase_uid,
            email=email,
            full_name=(claims.get("name") or email.split("@")[0])[:160],
            photo_url=(claims.get("picture") or None),
            auth_provider=provider,
        )
        db.add(user)
        try:
            db.flush()
        except IntegrityError:  # two tabs registering at once
            db.rollback()
            user = db.scalar(select(User).where(User.firebase_uid == firebase_uid))
            if user is None:
                raise api_error(
                    409, "account_exists", "An account with this email already exists. Sign in the way you did before."
                )
        else:
            created = True
            audit(db, user, "account.created", user.id, provider=provider)
    if user.disabled:
        raise api_error(403, "account_disabled", "This account has been disabled. Contact an administrator.")
    if user.email != email and not db.scalar(select(User.id).where(User.email == email)):
        user.email = email
    if claims.get("picture") and provider == "google" and not (user.photo_url or "").startswith("data:"):
        user.photo_url = claims["picture"][:1000]
    linked = set(user.auth_provider.split(",")) | {provider}
    user.auth_provider = ",".join(sorted(linked))
    if email in get_settings().admin_email_set and user.account_type != "administrator":
        user.account_type, user.onboarded = "administrator", True
        audit(db, user, "account.promoted", user.id, by="ADMIN_EMAILS")
    user.last_login_at = now()
    return user, created


def update_profile(db: Session, user: User, body) -> User:
    if body.full_name:
        user.full_name = body.full_name
    for field in ("job_title", "institution", "location", "bio"):
        if getattr(body, field) is not None:
            setattr(user, field, getattr(body, field))
    if body.photo is not None:
        user.photo_url = body.photo or None
    owns = user.organisation and user.organisation.owner_id == user.id
    if body.organisation_name and owns:
        user.organisation.name = body.organisation_name
    if body.account_type and body.account_type != user.account_type:
        if user.account_type == "administrator":
            raise api_error(
                409, "administrator", "An administrator's account type can only be changed by another administrator."
            )
        if body.account_type == "organisation":
            if not body.organisation_name:
                raise api_error(422, "organisation_name_required", "Enter your organisation's name.")
            org = Organisation(name=body.organisation_name, owner_id=user.id)
            db.add(org)
            db.flush()
            user.organisation = org
        elif user.organisation:
            leave(db, user)
        user.account_type = body.account_type
        audit(db, user, "account.type_changed", user.id, to=body.account_type)
    user.onboarded = True
    return user


def leave(db: Session, user: User) -> None:
    org = user.organisation
    db.execute(update(Experiment).where(Experiment.user_id == user.id).values(organisation_id=None))
    db.execute(update(Report).where(Report.user_id == user.id).values(organisation_id=None))
    if org.owner_id == user.id:
        if db.scalar(select(func.count(User.id)).where(User.organisation_id == org.id)) > 1:
            raise api_error(409, "team_not_empty", "Remove the other members of your organisation first.")
        user.organisation = None
        db.flush()
        db.execute(delete(Invitation).where(Invitation.organisation_id == org.id))
        db.delete(org)
    user.organisation = None
    if user.account_type == "organisation":
        user.account_type = "individual"
