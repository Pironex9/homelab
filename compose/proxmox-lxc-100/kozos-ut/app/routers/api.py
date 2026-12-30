"""For Home Assistant over the LAN. Pangolin blocks /api/* from outside."""
import hmac

from fastapi import APIRouter, Depends, HTTPException, Request

from app import clock
from app.models import Day


def require_token(request: Request) -> None:
    sent = request.headers.get("authorization", "")
    expected = f"Bearer {request.app.state.settings.api_token}"
    if not hmac.compare_digest(sent.encode(), expected.encode()):
        raise HTTPException(status_code=401)


router = APIRouter(prefix="/api", dependencies=[Depends(require_token)])


@router.get("/today")
def today(request: Request):
    date = clock.today()
    with request.app.state.db.session() as s:
        recorded = s.get(Day, date) is not None
    return {"date": date,
            "remind": not recorded and date >= request.app.state.settings.start_date}
