"""Admin commands. There is no mail server, so password reset lives here.

    docker compose exec kozos-ut python -m app.cli create-user anna "Anna" --car petrol
    docker compose exec kozos-ut python -m app.cli reset-password anna
    docker exec kozos-ut python -m app.cli check-backup daily-20270120T010000Z.sqlite
"""
from __future__ import annotations

import getpass
import sqlite3
import sys

from app import config, migrate, security
from app.db import Database
from app.models import User

MIN_PASSWORD = 8


def _db() -> Database:
    settings = config.load()
    migrate.run(settings.db_path, backup_dir=settings.backup_dir)
    return Database(settings.db_path)


def _ask_password(prompt: str = "Password: ") -> str:
    """getpass returns "" on an empty line, which hashes and stores happily.
    This is the only account creation path for a publicly reachable app."""
    password = getpass.getpass(prompt)
    if len(password) < MIN_PASSWORD:
        sys.exit(f"Password must be at least {MIN_PASSWORD} characters.")
    if password != getpass.getpass("Repeat: "):
        sys.exit("Passwords do not match.")
    return password


def create_user(username: str, name: str, car: str) -> None:
    if car not in ("petrol", "electric"):
        sys.exit("Car must be petrol or electric.")
    password = _ask_password()
    with _db().session() as s:
        if s.query(User).filter_by(username=username).one_or_none():
            sys.exit(f"User {username} already exists.")
        if s.query(User).filter_by(car=car).one_or_none():
            sys.exit(f"The {car} car already belongs to someone.")
        s.add(User(name=name, username=username, car=car,
                   password_hash=security.hash_password(password)))
    print(f"Created {username} (car={car}).")


def reset_password(username: str) -> None:
    password = _ask_password("New password: ")
    with _db().session() as s:
        user = s.query(User).filter_by(username=username).one_or_none()
        if user is None:
            sys.exit(f"No such user: {username}")
        user.password_hash = security.hash_password(password)
        user.failed_logins = 0
        user.locked_until = None
    print(f"Password reset for {username}.")


def check_backup(name: str) -> None:
    path = config.load().backup_dir / name
    try:
        # only look: never create the file, or a WAL next to it
        con = sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)
        result = con.execute("PRAGMA integrity_check").fetchone()[0]
        days, last = con.execute("SELECT count(*), max(date) FROM day").fetchone()
        con.close()
    except sqlite3.Error as e:
        sys.exit(f"NOT usable: {e}")
    if result != "ok":
        sys.exit(f"NOT usable: {result}")
    print(f"ok, {days} recorded days, the last is {last}")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["create-user", username, name, "--car", car]:
            create_user(username, name, car)
        case ["reset-password", username]:
            reset_password(username)
        case ["check-backup", name]:
            check_backup(name)
        case _:
            sys.exit("usage: create-user <username> <name> --car petrol|electric "
                     "| reset-password <username> | check-backup <file>")
