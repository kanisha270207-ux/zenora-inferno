"""Who can see what. Records with no owner are shared system records."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import api_error
from app.models.tables import Experiment, Report, User


def visible(model, user: User | None):
    owner = model.owner_id if hasattr(model, "owner_id") else model.user_id
    if user is None:  # setup commands work on shared records only
        return owner.is_(None)
    rules = [owner == user.id, owner.is_(None)]
    if model in (Experiment, Report) and user.organisation_id:
        rules.append(model.organisation_id == user.organisation_id)
    return or_(*rules)


def fetch(db: Session, model, id_: str | None, user: User, what: str):
    row = db.scalar(select(model).where(model.id == id_, visible(model, user))) if id_ else None
    if row is None:  # same answer for "missing" and "not yours"
        raise api_error(404, "not_found", f"That {what} was not found.")
    return row


def own(row, user: User):
    owner = row.owner_id if hasattr(row, "owner_id") else row.user_id
    if owner != user.id and user.account_type != "administrator":
        raise api_error(403, "not_owner", "Only the owner can change this.")
    return row
