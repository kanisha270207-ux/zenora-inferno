"""Command line tools. Run from the backend folder: python -m app.cli <command>"""

import argparse
import logging

from sqlalchemy import select

from app.database.migrate import upgrade
from app.database.session import SessionLocal
from app.models.tables import User
from app.services.starter import FLEET  # noqa: F401  used by the tests and the benchmark


def seed() -> None:
    upgrade()
    from app.services import starter

    starter.build()


def make_admin(email: str) -> None:
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email.strip().lower()))
        if not u:
            raise SystemExit("No account has that email. The person must sign in once first.")
        u.account_type, u.onboarded = "administrator", True
        db.commit()
    print(f"{email} is now an administrator")


def reset_password(email: str) -> None:
    import secrets

    from sqlalchemy import update

    from app.core.security import hash_password
    from app.models.tables import UserSession, now

    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email.strip().lower()))
        if not u or not u.firebase_uid.startswith("local:"):
            raise SystemExit("No built-in account has that email.")
        new = secrets.token_urlsafe(9) + "-7a"
        u.password_hash = hash_password(new)
        db.execute(update(UserSession).where(UserSession.user_id == u.id).values(revoked_at=now()))
        db.commit()
    print(f"New password for {email}: {new}\nSign in with it, then change it in Settings.")


if __name__ == "__main__":
    logging.basicConfig(level="WARNING")
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="create the database, load bundled data and train the starter models")
    sub.add_parser("migrate", help="apply database migrations")
    a = sub.add_parser("make-admin", help="give an existing account administrator access")
    a.add_argument("email")
    r = sub.add_parser("reset-password", help="give a built-in account a new random password")
    r.add_argument("email")
    b = sub.add_parser("blazewatch", help="reconstruct, forecast and plan for the Blazewatch fires, offline")
    b.add_argument("--scenario", choices=["CAL01", "BLIND01", "BLIND02"], help="run only one")
    b.add_argument("--quick", action="store_true", help="fewer samples: about two minutes per scenario")
    b.add_argument("--twins", action="store_true", help="also test on synthetic fires with known truth")
    args = p.parse_args()
    if args.command == "blazewatch":
        from app.blazewatch.run import main

        main(args.scenario, args.quick, args.twins)
    else:
        {"seed": seed, "migrate": upgrade, "reset-password": lambda: reset_password(args.email)}.get(
            args.command, lambda: make_admin(args.email)
        )()
