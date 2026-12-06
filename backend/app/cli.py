"""Operational commands.

python -m app.cli create-admin --email admin@example.com --name "Ops Admin"
python -m app.cli run-jobs
python -m app.cli seed-demo        # development only
"""

import argparse
import getpass
import sys

from sqlalchemy import func, select

from app.core.config import settings
from app.core.security import hash_password, password_problems, utcnow
from app.db.session import SessionLocal
from app.models import User
from app.models.enums import Role
from app.services.jobs import run_all


def create_admin(email: str, name: str, password: str | None) -> None:
    password = password or getpass.getpass("Password: ")
    problems = password_problems(password, staff=True)
    if problems:
        sys.exit(" ".join(problems))
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(func.lower(User.email) == email.lower())):
            sys.exit("A user with that email already exists.")
        db.add(
            User(
                email=email.lower(),
                full_name=name,
                role=Role.PLATFORM_ADMIN,
                password_hash=hash_password(password),
                email_verified_at=utcnow(),
            )
        )
        db.commit()
    print(f"Platform administrator {email} created.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="tether")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-admin")
    p.add_argument("--email", required=True)
    p.add_argument("--name", default="Platform Admin")
    p.add_argument("--password", help="Prompted for if omitted")
    sub.add_parser("run-jobs")
    sub.add_parser("seed-demo")
    args = parser.parse_args(argv)

    if args.command == "create-admin":
        create_admin(args.email, args.name, args.password)
    elif args.command == "run-jobs":
        with SessionLocal() as db:
            print(run_all(db))
    elif args.command == "seed-demo":
        if settings.environment == "production":
            sys.exit("Refusing to seed demo data in production.")
        from app.seed import seed_demo

        with SessionLocal() as db:
            seed_demo(db)


if __name__ == "__main__":
    main()
