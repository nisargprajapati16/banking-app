from __future__ import annotations

import argparse
import os
import sys

from app.db.connection import DatabaseManager
from app.services import auth_service


def cmd_init_db() -> int:
    db_path = os.getenv("DATABASE_PATH", "./banking.db").strip() or "./banking.db"
    db = DatabaseManager(db_path)
    db.init_db()
    print(f"Database initialized at {db_path}")
    return 0


def cmd_seed_admin() -> int:
    email = (os.getenv("BOOTSTRAP_ADMIN_EMAIL") or "").strip()
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD") or ""
    full_name = os.getenv("BOOTSTRAP_ADMIN_NAME") or "System Administrator"

    if not email or not password:
        print(
            "BOOTSTRAP_ADMIN_EMAIL or BOOTSTRAP_ADMIN_PASSWORD not set; skipping admin seed."
        )
        return 0

    db_path = os.getenv("DATABASE_PATH", "./banking.db").strip() or "./banking.db"
    rounds_raw = os.getenv("BCRYPT_ROUNDS", "12")
    try:
        rounds = int(rounds_raw)
    except ValueError:
        rounds = 12

    # Ensure schema exists before seeding
    db = DatabaseManager(db_path)
    db.init_db()

    created = auth_service.seed_admin(
        db,
        email=email,
        password=password,
        full_name=full_name,
        bcrypt_rounds=rounds,
    )
    if created:
        print(f"Seeded bootstrap admin user: {email.lower()}")
    else:
        print(f"Bootstrap admin user already exists: {email.lower()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Banking App CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("init-db", help="Initialize SQLite database schema")
    subparsers.add_parser("seed-admin", help="Idempotently seed bootstrap admin user")

    args = parser.parse_args(argv)
    if args.command == "init-db":
        return cmd_init_db()
    if args.command == "seed-admin":
        return cmd_seed_admin()
    return 1


if __name__ == "__main__":
    sys.exit(main())
