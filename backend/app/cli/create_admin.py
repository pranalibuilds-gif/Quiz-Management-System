import argparse
import asyncio

from pwdlib import PasswordHash
from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import create_database_engine, create_session_factory
from app.models import User, UserRole, UserStatus


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Provision the initial active Admin account.")
    parser.add_argument("--name")
    parser.add_argument("--email")
    parser.add_argument("--password")
    args = parser.parse_args()
    settings = get_settings()
    args.name = args.name or settings.admin_name
    args.email = args.email or settings.admin_email
    if args.password is None and settings.admin_password is not None:
        args.password = settings.admin_password.get_secret_value()

    missing = [
        option
        for option, value in (
            ("--name / ADMIN_NAME", args.name),
            ("--email / ADMIN_EMAIL", args.email),
            ("--password / ADMIN_PASSWORD", args.password),
        )
        if not value
    ]
    if missing:
        parser.error(f"Missing required values: {', '.join(missing)}")
    if len(args.password) < 12:
        parser.error("Admin password must contain at least 12 characters.")

    args.name = args.name.strip()
    args.email = args.email.strip().lower()
    if not args.name or "@" not in args.email:
        parser.error("A non-empty name and valid email address are required.")
    return args


async def _provision_admin(name: str, email: str, password: str) -> bool:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    password_hash = PasswordHash.recommended().hash(password)

    try:
        async with session_factory() as session:
            async with session.begin():
                existing_user = await session.scalar(
                    select(User).where(func.lower(User.email) == email)
                )
                if existing_user is not None:
                    if existing_user.role != UserRole.ADMIN:
                        raise ValueError(f"{email} is already registered as a non-admin user.")
                    return False

                session.add(
                    User(
                        name=name,
                        email=email,
                        password_hash=password_hash,
                        role=UserRole.ADMIN,
                        status=UserStatus.ACTIVE,
                    )
                )
        return True
    finally:
        await engine.dispose()


def main() -> None:
    args = _arguments()
    created = asyncio.run(_provision_admin(args.name, args.email, args.password))
    if created:
        print(f"Created active Admin account for {args.email}.")
    else:
        print(f"Admin account for {args.email} already exists; no changes made.")


if __name__ == "__main__":
    main()
