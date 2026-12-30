"""Runtime settings, read once from the environment."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

GENERATE = 'python -c "import secrets;print(secrets.token_urlsafe(48))"'


def _required(name: str) -> str:
    """Absent and empty are the same failure: docker compose always sets the
    variable, so os.environ[name] alone would let a blank .env through and the
    app would sign every session with an empty key."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is empty or unset. Generate one with: {GENERATE}")
    return value


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    secret_key: str
    api_token: str
    # Session cookies carry Secure by default. Turning it off is for reaching
    # the app over plain http on the LAN or in the screenshot loop: a browser
    # drops a Secure cookie on an http origin, and the login form then just
    # reloads with no error to show for it.
    https_only: bool = True
    # The first shared day. An unrecorded weekday before it is not a gap.
    start_date: str = "2027-01-15"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "db.sqlite"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backup"


def load() -> Settings:
    start = os.environ.get("KOZOS_UT_START_DATE", "").strip() or "2027-01-15"
    return Settings(
        data_dir=Path(os.environ.get("KOZOS_UT_DATA", "/data")),
        secret_key=_required("KOZOS_UT_SECRET_KEY"),
        api_token=_required("KOZOS_UT_API_TOKEN"),
        https_only=os.environ.get("KOZOS_UT_HTTPS_ONLY", "1") != "0",
        start_date=date.fromisoformat(start).isoformat(),
    )
