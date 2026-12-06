from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import hash_password, verify_password
from app.db.database import SessionLocal
from app.db.models import AuditLog, AuthSession, Organization, User, utcnow
from app.deployment_validation import DEFAULT_DEMO_PASSWORDS, unrotated_demo_users, validate_production_settings


def rotate_demo_password(db: Session, *, organization_code: str, email: str,
                         password: str, settings=None) -> int:
    settings = settings or get_settings()
    if not settings.demo_mode:
        raise ValueError("DEMO_MODE must be enabled for this operator operation")
    normalized_email = email.strip().lower()
    organization = db.scalar(select(Organization).where(Organization.code == organization_code.strip(),
                                                         Organization.is_demo.is_(True)))
    if not organization:
        raise ValueError("No demo organization matches the explicit organization scope")
    user = db.scalar(select(User).where(User.organization_id == organization.id,
                                        User.email == normalized_email, User.is_active.is_(True)))
    if not user:
        raise ValueError("No active user matches the organization and email scope")
    if not 16 <= len(password) <= 200 or password in DEFAULT_DEMO_PASSWORDS or password == settings.demo_user_password:
        raise ValueError("Use a unique, non-default password between 16 and 200 characters")
    others = db.scalars(select(User).join(Organization, User.organization_id == Organization.id)
                        .where(Organization.is_demo.is_(True), User.is_active.is_(True), User.id != user.id)).all()
    if any(verify_password(password, candidate.password_hash) for candidate in others):
        raise ValueError("Each active demo user must have a distinct password")

    now = utcnow()
    user.password_hash = hash_password(password)
    user.password_rotated_at = now
    revoked = db.execute(update(AuthSession).where(AuthSession.user_id == user.id,
                                                    AuthSession.revoked_at.is_(None))
                         .values(revoked_at=now).execution_options(synchronize_session=False)).rowcount or 0
    db.add(AuditLog(organization_id=organization.id, actor_user_id=None,
                    action="operator.demo_password_rotated", entity_type="user", entity_id=user.id,
                    details={"method": "interactive_operator_cli", "sessions_revoked": revoked}))
    db.commit()
    return revoked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.operator_cli")
    commands = parser.add_subparsers(dest="command", required=True)
    rotate = commands.add_parser("rotate-demo-password", help="Rotate one demo user's password and revoke their sessions")
    rotate.add_argument("--organization-code", required=True)
    rotate.add_argument("--email", required=True)
    commands.add_parser("validate-deployment", help="Check production configuration without printing secrets")
    commands.add_parser("list-demo-users-needing-rotation", help="List active demo account scopes awaiting local rotation")
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.command == "rotate-demo-password":
        password = getpass.getpass("New password (input hidden): ")
        confirmation = getpass.getpass("Repeat new password: ")
        if password != confirmation:
            print("Passwords did not match.", file=sys.stderr)
            return 2
        with SessionLocal() as db:
            try:
                count = rotate_demo_password(db, organization_code=args.organization_code,
                                             email=args.email, password=password, settings=settings)
            except ValueError as exc:
                db.rollback()
                print(str(exc), file=sys.stderr)
                return 2
        print(f"Password rotation completed for the explicitly scoped demo account; revoked sessions: {count}.")
        return 0
    if args.command == "list-demo-users-needing-rotation":
        if not settings.demo_mode:
            print("DEMO_MODE must be enabled for this operator operation.", file=sys.stderr)
            return 2
        with SessionLocal() as db:
            pending = unrotated_demo_users(db)
        for organization_code, email in pending:
            print(f"{organization_code}\t{email}")
        print(f"Pending active demo accounts: {len(pending)}")
        return 0
    errors = validate_production_settings(settings)
    if not errors:
        with SessionLocal() as db:
            pending = unrotated_demo_users(db)
        if pending:
            errors.append(f"{len(pending)} active demo account(s) still require individual password rotation")
    if errors:
        print("Production preflight failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 2
    print("Production configuration preflight passed; no secrets were displayed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
