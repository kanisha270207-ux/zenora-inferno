"""Authentication, server-side sessions and role-based access control.

Identity is proven by Firebase. The browser sends a Firebase ID token once; this module verifies its
signature, audience, issuer and expiry, then opens a server-side session. The browser only holds an
opaque random cookie (HttpOnly, SameSite=Lax, Secure in production) and the database only holds its hash.
"""

import hashlib
import logging
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta

import firebase_admin
from fastapi import Depends, HTTPException, Request, Response
from firebase_admin import auth as fb_auth
from firebase_admin import credentials
from firebase_admin import exceptions as fb_exceptions
from google.auth.credentials import AnonymousCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.tables import AuditEvent, User, UserSession, now

log = logging.getLogger("zenora.auth")

# What each account type may do. Administrators hold every capability.
CAPABILITIES: dict[str, set[str]] = {
    "individual": {"simulate"},
    "student": {"simulate", "experiment", "analytics", "export"},
    "researcher": {"simulate", "experiment", "analytics", "export", "data.write", "model.train"},
    "organisation": {"simulate", "experiment", "analytics", "export", "data.write", "model.train", "team"},
}
CAPABILITIES["administrator"] = set().union(*CAPABILITIES.values()) | {"admin"}


def api_error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


class TokenCheckOnly(credentials.Base):
    """firebase-admin insists on a credential object, but checking signatures never uses it.
    An anonymous one means no service-account key has to exist on the server."""

    def get_credential(self):
        return AnonymousCredentials()


_init_lock = threading.Lock()


def _firebase_app():
    settings = get_settings()
    with _init_lock:
        try:
            return firebase_admin.get_app()
        except ValueError:
            if settings.firebase_auth_emulator_host:
                os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = settings.firebase_auth_emulator_host
            else:
                os.environ.pop("FIREBASE_AUTH_EMULATOR_HOST", None)
            # Verifying ID tokens needs only the project ID and Google's public certificates.
            return firebase_admin.initialize_app(TokenCheckOnly(), {"projectId": settings.firebase_project_id})


def verify_id_token(token: str) -> dict:
    if not get_settings().auth_configured:
        raise api_error(
            503, "auth_not_configured", "Sign-in is not set up on this server yet. Add the Firebase settings to .env."
        )
    try:
        return fb_auth.verify_id_token(token, app=_firebase_app(), clock_skew_seconds=10)
    except fb_auth.CertificateFetchError:
        log.exception("Could not fetch Google public certificates")
        raise api_error(
            503, "auth_unavailable", "Sign-in could not be checked with Google just now. Try again in a minute."
        )
    except (ValueError, fb_exceptions.FirebaseError) as exc:
        log.warning("Rejected ID token", extra={"fields": {"reason": type(exc).__name__}})
        raise api_error(401, "invalid_token", "That sign-in has expired or is not valid. Sign in again.")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=2**26).hex()}"


_DUMMY = hash_password(secrets.token_hex(8))


def check_password(password: str, stored: str | None) -> bool:
    """Takes the same time whether or not the account exists."""
    _, salt, digest = (stored or _DUMMY).split("$")
    got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=2**26).hex()
    return secrets.compare_digest(got, digest) and stored is not None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def open_session(db: Session, user: User, request: Request, response: Response) -> None:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    ttl = timedelta(hours=settings.session_ttl_hours)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=_hash(token),
            expires_at=now() + ttl,
            user_agent=(request.headers.get("user-agent") or "")[:300],
        )
    )
    response.set_cookie(
        settings.cookie_name,
        token,
        max_age=int(ttl.total_seconds()),
        httponly=True,
        secure=settings.production,
        samesite="lax",
        path="/",
    )


def current_session(request: Request, db: Session = Depends(get_db)) -> UserSession:
    token = request.cookies.get(get_settings().cookie_name)
    row = db.scalar(select(UserSession).where(UserSession.token_hash == _hash(token))) if token else None
    if row is None or row.revoked_at is not None or row.expires_at <= now():
        raise api_error(401, "not_signed_in", "Sign in to continue.")
    if row.user.disabled:
        raise api_error(403, "account_disabled", "This account has been disabled. Contact an administrator.")
    return row


def current_user(session: UserSession = Depends(current_session)) -> User:
    return session.user


def can(user: User, capability: str) -> bool:
    return capability in CAPABILITIES.get(user.account_type, set())


def require(capability: str):
    def check(user: User = Depends(current_user)) -> User:
        if not can(user, capability):
            raise api_error(403, "not_allowed", "Your account type does not include this feature.")
        return user

    return check


def audit(db: Session, user: User | None, action: str, target: str = "", **detail) -> None:
    db.add(AuditEvent(user_id=user.id if user else None, action=action, target=target, detail=detail))


class RateLimiter:
    """Small in-process sliding window. Put a shared limiter in front when running several instances."""

    def __init__(self, limit: int, seconds: int):
        self.limit, self.seconds = limit, seconds
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def __call__(self, request: Request) -> None:
        key = request.client.host if request.client else "unknown"
        t = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and t - q[0] > self.seconds:
                q.popleft()
            if len(q) >= self.limit:
                raise api_error(429, "too_many_requests", "Too many attempts. Wait a minute and try again.")
            q.append(t)


login_limiter = RateLimiter(30, 60)
_jobs = threading.BoundedSemaphore(get_settings().max_concurrent_jobs)


def compute_slot():
    """Caps heavy work (training, experiments) so one user cannot starve the server."""
    if not _jobs.acquire(timeout=20):
        raise api_error(429, "busy", "The server is busy with other runs. Try again in a moment.")
    try:
        yield
    finally:
        _jobs.release()
