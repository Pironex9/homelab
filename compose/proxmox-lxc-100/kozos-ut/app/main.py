from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app import backup, clock, config, migrate, money
from app.db import Database
from app.routers import api, auth, home, month, refuels, settings as settings_router
from app.strings import hu

BASE_DIR = Path(__file__).parent

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = _settings
    migrate.run(settings.db_path, backup_dir=settings.backup_dir)
    app.state.settings = settings
    app.state.db = Database(settings.db_path)
    app.state.templates = Jinja2Templates(directory=BASE_DIR / "templates")
    # Integer cents in, "3,36 €" out. Never divide in a template.
    app.state.templates.env.filters.update(
        eur=money.fmt_eur, plus=money.fmt_plus, km=money.fmt_km, num=hu.number,
        num1=hu.number1, litres=hu.litres,
        month=hu.month_label, month_name=hu.month_name, month_from=hu.month_from,
        month_of=hu.month_of,
        day=hu.day_label, time=clock.local_time, stamp=hu.stamp)
    task = asyncio.create_task(
        backup.nightly_task(settings.db_path, settings.backup_dir))
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


_settings = config.load()   # once, at import: the middleware needs it early

if not _settings.https_only:
    log.warning("KOZOS_UT_HTTPS_ONLY=0: session cookies are sent without the "
                "Secure flag. Never do this on the public route.")

# openapi_url off as well as the docs pages: it would publish the whole route
# table.
app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    SessionMiddleware,
    secret_key=_settings.secret_key,
    # Secure cookie, so a plain-http origin silently drops it and the login
    # form just reloads. KOZOS_UT_HTTPS_ONLY=0 is for reaching the app over
    # http on the LAN or in the screenshot loop, never for the public route.
    https_only=_settings.https_only,
    same_site="lax",
    max_age=90 * 24 * 60 * 60,
)


_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def origin_guard(request: Request, call_next):
    """CSRF: the app is public on a registrable domain shared with other apps,
    so SameSite=Lax alone is not enough. A browser always sends Origin or
    Sec-Fetch-Site on a cross-site POST; clients that send neither (curl, old
    browsers) pass. uvicorn's forwarded-allow-ips does not rewrite Host, so a
    proxy's X-Forwarded-Host is accepted as well."""
    if request.method in _UNSAFE:
        origin = request.headers.get("origin")
        if origin is not None:
            hosts = {request.headers.get("host"),
                     request.headers.get("x-forwarded-host")}
            try:
                known = urlsplit(origin).netloc in hosts
            except ValueError:   # "http://[::1"
                known = False
            if not known:
                return PlainTextResponse("forbidden", status_code=403)
        elif request.headers.get("sec-fetch-site") not in (
                None, "same-origin", "none"):
            return PlainTextResponse("forbidden", status_code=403)
    return await call_next(request)


app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
app.include_router(auth.router)
app.include_router(home.router)
app.include_router(month.router)
app.include_router(settings_router.router)
app.include_router(refuels.router)
app.include_router(api.router)


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest() -> FileResponse:
    """At the root, so the installed app's scope is the whole site rather than
    /static/."""
    return FileResponse(BASE_DIR / "static" / "manifest.webmanifest",
                        media_type="application/manifest+json")


@app.get("/health")
def health() -> PlainTextResponse:
    return PlainTextResponse("ok")
