"""Sign-in for the passcode-protected 造 tools."""
from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from app.core import owner
from app.core.config import get_settings

router = APIRouter(prefix="/owner", tags=["owner"])


class Passcode(BaseModel):
    passcode: str


def _status(signed_in: bool) -> dict:
    return {"protected": bool(get_settings().tools_passcode), "signed_in": signed_in}


@router.get("")
def status(request: Request):
    return _status(owner.is_owner(request))


@router.post("/sign-in")
def sign_in(payload: Passcode, request: Request, response: Response):
    if get_settings().tools_passcode:
        owner.sign_in(request, response, payload.passcode)
    return _status(True)
