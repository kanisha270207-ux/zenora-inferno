from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    api_error,
    audit,
    check_password,
    current_session,
    current_user,
    hash_password,
    login_limiter,
    open_session,
    verify_id_token,
)
from app.database.session import get_db
from app.models.tables import Invitation, User, UserSession, now
from app.schemas.requests import LoginIn, PasswordIn, ProfileIn, RegisterIn, RoleIn, SessionIn
from app.services import accounts

router = APIRouter(prefix="/auth", tags=["Sign-in and profile"])


@router.get("/config")
def config():
    """Public Firebase web configuration. Contains no secrets."""
    s = get_settings()
    return {
        "mode": s.auth_mode,
        "configured": s.auth_configured,
        "api_key": s.firebase_api_key,
        "auth_domain": s.firebase_auth_domain or f"{s.firebase_project_id}.firebaseapp.com",
        "project_id": s.firebase_project_id,
        "app_id": s.firebase_app_id,
        "emulator_host": s.firebase_auth_emulator_host,
    }


@router.post("/session", dependencies=[Depends(login_limiter)])
def create_session(body: SessionIn, request: Request, response: Response, db: Session = Depends(get_db)):
    """Exchange a Firebase ID token for a server session cookie."""
    if get_settings().auth_mode != "firebase":
        raise api_error(404, "not_available", "Firebase sign-in is not in use on this server.")
    user, created = accounts.sign_in(db, verify_id_token(body.id_token))
    open_session(db, user, request, response)
    audit(db, user, "session.opened")
    db.commit()
    return {"user": accounts.profile(user), "created": created}


def _local_only():
    if get_settings().auth_mode != "accounts":
        raise api_error(404, "not_available", "This server does not use built-in passwords.")


@router.post("/register", status_code=201, dependencies=[Depends(login_limiter), Depends(_local_only)])
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    """Built-in accounts: create one and sign in."""
    user = accounts.register_local(db, body)
    open_session(db, user, request, response)
    db.commit()
    return {"user": accounts.profile(user), "created": True}


@router.post("/login", dependencies=[Depends(login_limiter)])
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    mode = get_settings().auth_mode
    if mode == "firebase":
        raise api_error(404, "not_available", "This server signs people in with Firebase.")
    user = accounts.enter_open(db, body) if mode == "open" else accounts.login_local(db, body)
    open_session(db, user, request, response)
    audit(db, user, "session.opened")
    db.commit()
    return {"user": accounts.profile(user), "created": False}


@router.post("/password", status_code=204, dependencies=[Depends(login_limiter), Depends(_local_only)])
def change_password(body: PasswordIn, current: UserSession = Depends(current_session), db: Session = Depends(get_db)):
    if not check_password(body.current_password, current.user.password_hash):
        raise api_error(403, "wrong_password", "Your current password is not right.")
    current.user.password_hash = hash_password(body.new_password)
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == current.user_id, UserSession.id != current.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now())
    )
    audit(db, current.user, "password.changed")
    db.commit()


@router.delete("/session", status_code=204)
def sign_out(response: Response, session: UserSession = Depends(current_session), db: Session = Depends(get_db)):
    session.revoked_at = now()
    audit(db, session.user, "session.closed")
    db.commit()
    response.delete_cookie(get_settings().cookie_name, path="/")


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    invites = db.scalars(select(Invitation).where(Invitation.email == user.email)).all()
    return {
        **accounts.profile(user),
        "invitations": [{"id": i.id, "organisation": i.organisation.name} for i in invites],
    }


@router.patch("/me")
def edit(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    accounts.update_profile(db, user, body)
    db.commit()
    return accounts.profile(user)


@router.put("/role")
def choose_role(body: RoleIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if get_settings().auth_mode != "open":
        raise api_error(403, "not_allowed", "Ask an administrator to change your role.")
    accounts.set_role(db, user, body.role)
    db.commit()
    return accounts.profile(user)


@router.get("/sessions")
def sessions(current: UserSession = Depends(current_session), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == current.user_id, UserSession.revoked_at.is_(None), UserSession.expires_at > now())
        .order_by(UserSession.created_at.desc())
    )
    return [
        {
            "id": r.id,
            "created_at": r.created_at,
            "expires_at": r.expires_at,
            "user_agent": r.user_agent,
            "current": r.id == current.id,
        }
        for r in rows
    ]


@router.post("/sessions/revoke-others", status_code=204)
def revoke_others(current: UserSession = Depends(current_session), db: Session = Depends(get_db)):
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == current.user_id, UserSession.id != current.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now())
    )
    audit(db, current.user, "session.others_revoked")
    db.commit()


@router.post("/invitations/{invite_id}/accept")
def accept(invite_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    inv = db.get(Invitation, invite_id)
    if not inv or inv.email != user.email:
        raise api_error(404, "not_found", "That invitation was not found.")
    if user.organisation:
        raise api_error(409, "already_in_team", "Leave your current organisation before joining another.")
    user.organisation = inv.organisation
    if user.account_type != "administrator":
        user.account_type = "organisation"
    user.onboarded = True
    db.delete(inv)
    audit(db, user, "team.joined", inv.organisation_id)
    db.commit()
    return accounts.profile(user)


@router.delete("/invitations/{invite_id}", status_code=204)
def decline(invite_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    inv = db.get(Invitation, invite_id)
    if not inv or inv.email != user.email:
        raise api_error(404, "not_found", "That invitation was not found.")
    db.delete(inv)
    db.commit()
