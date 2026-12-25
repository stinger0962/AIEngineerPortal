"""One shared passcode for the 造 tools, which spend real money on every run. It guards
starting work and deleting; finished items can be read by anyone.

Set TOOLS_PASSCODE to switch it on; while it is empty the tools stay open. The browser
keeps a cookie derived from the passcode, so changing the passcode signs everyone out.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Dict, List

from fastapi import HTTPException, Request, Response

from app.core.config import get_settings

COOKIE = "tools_owner"
_MAX_AGE = 180 * 24 * 3600
_WINDOW_S, _MAX_WRONG = 600, 8
_wrong: Dict[str, List[float]] = {}


def _token(passcode: str) -> str:
    # The database address holds a password only the server knows. Without it, anyone
    # could compute the cookie for each guess and get past the limit in sign_in().
    key = f"{passcode}|{get_settings().database_url}"
    return hmac.new(key.encode(), b"portal-tools-owner-v1", hashlib.sha256).hexdigest()


def is_owner(request: Request) -> bool:
    passcode = get_settings().tools_passcode
    return not passcode or hmac.compare_digest(request.cookies.get(COOKIE, ""), _token(passcode))


def require_owner(request: Request) -> None:
    if not is_owner(request):
        raise HTTPException(status_code=401, detail="请先输入访问口令。")


def require_owner_to_change(request: Request) -> None:
    """For a whole router: reading is public, anything else needs the passcode. Reads that
    are not public ask for require_owner themselves."""
    if request.method not in ("GET", "HEAD"):
        require_owner(request)


def sign_in(request: Request, response: Response, given: str) -> None:
    """Check the passcode and remember this browser. Wrong guesses are limited per address."""
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
    now = time.monotonic()
    recent = [t for t in _wrong.get(ip, []) if now - t < _WINDOW_S]
    if len(recent) >= _MAX_WRONG:
        raise HTTPException(status_code=429, detail="试错太多次了，请十分钟后再来。")
    passcode = get_settings().tools_passcode
    if not hmac.compare_digest(given.strip().encode(), passcode.encode()):
        if len(_wrong) > 1000:
            _wrong.clear()
        _wrong[ip] = [*recent, now]
        raise HTTPException(status_code=401, detail="口令不对。")
    _wrong.pop(ip, None)
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, _token(passcode), max_age=_MAX_AGE, httponly=True, secure=secure, samesite="lax")
