from fastapi import APIRouter, Depends
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.security import api_error, audit, require
from app.database.session import get_db
from app.models.tables import AuditEvent, Experiment, Invitation, Simulation, User, UserSession, now
from app.schemas.requests import AdminUserIn, InviteIn
from app.services import accounts

router = APIRouter(tags=["Team and administration"])
team_user, admin_user = require("team"), require("admin")


def _org(user: User):
    if not user.organisation:
        raise api_error(409, "no_organisation", "You are not part of an organisation yet.")
    return user.organisation


def _owner(user: User):
    org = _org(user)
    if org.owner_id != user.id:
        raise api_error(403, "not_owner", "Only the organisation owner can manage members.")
    return org


@router.get("/team")
def team(user: User = Depends(team_user), db: Session = Depends(get_db)):
    org = _org(user)
    members = db.scalars(select(User).where(User.organisation_id == org.id).order_by(User.created_at)).all()
    invites = (
        db.scalars(select(Invitation).where(Invitation.organisation_id == org.id).order_by(Invitation.created_at)).all()
        if org.owner_id == user.id
        else []
    )
    return {
        "organisation": {"id": org.id, "name": org.name, "is_owner": org.owner_id == user.id},
        "members": [
            {
                "id": m.id,
                "full_name": m.full_name,
                "email": m.email,
                "photo_url": m.photo_url,
                "is_owner": m.id == org.owner_id,
                "last_login_at": m.last_login_at,
            }
            for m in members
        ],
        "invitations": [{"id": i.id, "email": i.email, "created_at": i.created_at} for i in invites],
    }


@router.post("/team/invitations", status_code=201)
def invite(body: InviteIn, user: User = Depends(team_user), db: Session = Depends(get_db)):
    org = _owner(user)
    if db.scalar(select(User.id).where(User.email == body.email, User.organisation_id == org.id)):
        raise api_error(409, "already_member", "That person is already in your organisation.")
    if db.scalar(select(Invitation.id).where(Invitation.organisation_id == org.id, Invitation.email == body.email)):
        raise api_error(409, "already_invited", "That person has already been invited.")
    db.add(Invitation(organisation_id=org.id, email=body.email))
    audit(db, user, "team.invited", org.id)
    db.commit()
    return {"email": body.email}


@router.delete("/team/invitations/{invite_id}", status_code=204)
def withdraw(invite_id: str, user: User = Depends(team_user), db: Session = Depends(get_db)):
    org = _owner(user)
    inv = db.get(Invitation, invite_id)
    if not inv or inv.organisation_id != org.id:
        raise api_error(404, "not_found", "That invitation was not found.")
    db.delete(inv)
    db.commit()


@router.delete("/team/members/{member_id}", status_code=204)
def remove(member_id: str, user: User = Depends(team_user), db: Session = Depends(get_db)):
    org = _owner(user)
    m = db.get(User, member_id)
    if not m or m.organisation_id != org.id or m.id == user.id:
        raise api_error(404, "not_found", "That member was not found.")
    accounts.leave(db, m)
    audit(db, user, "team.member_removed", m.id)
    db.commit()


@router.get("/admin/users")
def users(q: str = "", user: User = Depends(admin_user), db: Session = Depends(get_db)):
    stmt = select(User).order_by(User.created_at.desc()).limit(200)
    if q:
        like = "%" + q.lower().replace("\\", "").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(User.email.like(like, escape="\\") | func.lower(User.full_name).like(like, escape="\\"))
    return [accounts.profile(u) for u in db.scalars(stmt)]


@router.patch("/admin/users/{user_id}")
def change_user(user_id: str, body: AdminUserIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        raise api_error(404, "not_found", "That user was not found.")
    if target.id == user.id:
        raise api_error(409, "own_account", "Ask another administrator to change your own account.")
    if body.account_type:
        if body.account_type == "organisation" and not target.organisation:
            raise api_error(409, "no_organisation", "That person needs to create or join an organisation first.")
        if (
            target.account_type == "organisation"
            and target.organisation
            and body.account_type in ("individual", "student", "researcher")
        ):
            accounts.leave(db, target)
        target.account_type = body.account_type
    if body.disabled is not None:
        target.disabled = body.disabled
        if body.disabled:
            db.execute(
                update(UserSession)
                .where(UserSession.user_id == target.id, UserSession.revoked_at.is_(None))
                .values(revoked_at=now())
            )
    audit(db, user, "admin.user_changed", target.id, **body.model_dump(exclude_none=True))
    db.commit()
    return accounts.profile(target)


@router.get("/admin/activity")
def activity(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    count = lambda m: db.scalar(select(func.count()).select_from(m))
    rows = db.execute(
        select(AuditEvent, User.email)
        .outerjoin(User, User.id == AuditEvent.user_id)
        .order_by(AuditEvent.id.desc())
        .limit(100)
    ).all()
    return {
        "totals": {"users": count(User), "simulations": count(Simulation), "experiments": count(Experiment)},
        "events": [
            {
                "id": e.id,
                "email": email,
                "action": e.action,
                "target": e.target,
                "detail": e.detail,
                "created_at": e.created_at,
            }
            for e, email in rows
        ],
    }
