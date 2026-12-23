"""Create an account, or set a new password for one. There is no public sign-up.

    python scripts/create_user.py --email you@example.com --role admin
    python scripts/create_user.py --email you@example.com --reset-password

The password is asked for on the terminal. Automation can pass it in RECRUIT_LENS_PASSWORD.
"""

import argparse
import asyncio
from getpass import getpass
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import select, update

from app.auth.schemas import EMAIL_PATTERN
from app.auth.security import hash_password, validate_password_policy
from app.db.models import RefreshTokenRecord, User
from app.db.session import AsyncSessionLocal, migrate_db


async def save_user(email: str, password: str, full_name: str, role: str, reset: bool) -> str:
    """Create the account or reset its password. Raises ValueError with a readable reason."""
    email = email.strip().lower()
    if not re.match(EMAIL_PATTERN, email):
        raise ValueError(f"'{email}' is not an email address.")
    valid, reason = validate_password_policy(password)
    if not valid:
        raise ValueError(reason)

    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if reset:
            if user is None:
                raise ValueError(f"No account '{email}'.")
            user.hashed_password = hash_password(password)
            await db.execute(
                update(RefreshTokenRecord)
                .where(RefreshTokenRecord.user_id == user.id)
                .values(is_revoked=True)
            )
            await db.commit()
            return f"New password set for {email}. Other sessions end within the hour."
        if user is not None:
            raise ValueError(f"'{email}' already exists. Use --reset-password to change it.")
        db.add(
            User(
                email=email,
                hashed_password=hash_password(password),
                full_name=full_name,
                role=role,
            )
        )
        await db.commit()
        return f"Created {role} account {email}."


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Recruit Lens account")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="")
    parser.add_argument("--role", default="recruiter", choices=["admin", "recruiter", "reviewer"])
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args()

    password = os.environ.get("RECRUIT_LENS_PASSWORD")
    if password is None:
        password = getpass("Password: ")
        if getpass("Repeat password: ") != password:
            sys.exit("The passwords do not match.")

    async def run() -> str:
        await migrate_db()
        return await save_user(args.email, password, args.name, args.role, args.reset_password)

    try:
        print(asyncio.run(run()))
    except ValueError as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
