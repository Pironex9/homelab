"""The only source of "today". Recorded days are local calendar dates, so
date.today() (the container's zone, UTC unless TZ is set) must never be used."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo("Europe/Bratislava")


def today() -> str:
    return datetime.now(LOCAL).date().isoformat()


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def local(utc: str) -> datetime:
    """A now_utc() stamp as the phone's clock shows it."""
    at = datetime.strptime(utc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return at.astimezone(LOCAL)


def local_time(utc: str) -> str:
    at = local(utc)
    return f"{at.hour}:{at.minute:02d}"
