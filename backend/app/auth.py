"""Access rules.

Jules Intel is open: there is no password wall, so anyone with the link goes straight in.
The only protected address is the daily rate refresh (/api/cron/*), which Vercel Cron
calls with CRON_SECRET.

/login and /logout are kept only so old links and bookmarks still land somewhere sensible.
"""
from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

router = APIRouter(include_in_schema=False)


@router.get("/login")
def login_page():
    return RedirectResponse("/app", status_code=303)


@router.get("/logout")
def logout():
    # clears the cookie the old password version set, if a browser still has it
    resp = RedirectResponse("/", status_code=303)
    resp.delete_cookie("nexora_session", path="/")
    return resp


def cron_authorized(request: Request) -> bool:
    """Vercel Cron sends 'Authorization: Bearer <CRON_SECRET>'. Fails closed if no secret is set."""
    secret = os.environ.get("CRON_SECRET", "")
    if not secret:
        return False
    return hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {secret}")
