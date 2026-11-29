"""Optional password protection for hosted deployments.

Login is OFF unless the environment variable NEXORA_ACCESS_PASSWORD is set, so running
Jules Intel on your own computer works exactly as before. When it is set (e.g. on Vercel):

* every page and API call requires a signed session cookie, obtained at /login
* the cookie is HttpOnly, SameSite=Lax, Secure on HTTPS and expires after 12 hours
* the cookie is signed with NEXORA_SECRET_KEY if provided, otherwise with a key derived
  from the password (changing the password therefore signs everyone out)
* /api/cron/* is exempt from the cookie check because it is protected by CRON_SECRET
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import html
import os
import time

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

COOKIE = "nexora_session"
SESSION_SECONDS = 12 * 3600
PUBLIC_PATHS = ("/login", "/logout", "/api/cron/", "/static/css/")

router = APIRouter(include_in_schema=False)


def _password() -> str:
    return os.environ.get("NEXORA_ACCESS_PASSWORD", "")


def enabled() -> bool:
    return bool(_password())


def _key() -> bytes:
    explicit = os.environ.get("NEXORA_SECRET_KEY", "")
    base = explicit or ("nexora-session:" + _password())
    return hashlib.sha256(base.encode()).digest()


def make_token(now: float | None = None) -> str:
    exp = int((time.time() if now is None else now) + SESSION_SECONDS)
    sig = hmac.new(_key(), str(exp).encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def valid_token(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    exp, sig = token.split(".", 1)
    if not exp.isdigit() or int(exp) < time.time():
        return False
    expected = hmac.new(_key(), exp.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def _password_ok(given: str) -> bool:
    a = hashlib.sha256(given.encode()).digest()
    b = hashlib.sha256(_password().encode()).digest()
    return hmac.compare_digest(a, b)


async def guard(request: Request, call_next):
    """Middleware: block everything except public paths unless signed in."""
    path = request.url.path
    if not enabled() or path.startswith(PUBLIC_PATHS) or valid_token(request.cookies.get(COOKIE)):
        return await call_next(request)
    if path.startswith("/api/"):
        return JSONResponse({"detail": "Sign in required"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


def _is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "") == "https"


def _page(error: str = "") -> HTMLResponse:
    err = f'<div class="callout bad" style="margin-bottom:16px">{html.escape(error)}</div>' if error else ""
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Sign in · Jules Intel</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/static/css/app.css"></head>
<body><main style="min-height:100vh;display:grid;place-items:center;padding:24px">
<form method="post" action="/login" class="card" style="width:min(360px,100%)"><div class="card-body" style="padding:24px">
<div class="brand" style="padding:0 0 24px"><div class="brand-mark" aria-hidden="true"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M15 4v10.5a4.5 4.5 0 0 1-9 0"/></svg></div>
<div><div class="brand-name">Jules Intel</div><div class="brand-sub">Financial Intelligence</div></div></div>
{err}<label class="field">Access password<input type="password" name="password" autocomplete="current-password" required autofocus></label>
<button class="btn primary" type="submit" style="width:100%;justify-content:center;margin-top:16px">Sign in</button>
</div></form></main></body></html>""", status_code=401 if error else 200)


@router.get("/login")
def login_page():
    if not enabled():
        return RedirectResponse("/", status_code=303)
    return _page()


@router.post("/login")
async def login(request: Request, password: str = Form("")):
    if not enabled():
        return RedirectResponse("/", status_code=303)
    if not _password_ok(password):
        await asyncio.sleep(1.0)  # slows down password guessing
        return _page("Incorrect password")
    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(COOKIE, make_token(), max_age=SESSION_SECONDS, httponly=True, samesite="lax",
                    secure=_is_https(request), path="/")
    return resp


@router.get("/logout")
def logout():
    resp = RedirectResponse("/login" if enabled() else "/", status_code=303)
    resp.delete_cookie(COOKIE, path="/")
    return resp


def cron_authorized(request: Request) -> bool:
    """Vercel Cron sends 'Authorization: Bearer <CRON_SECRET>'. Fails closed if no secret is set."""
    secret = os.environ.get("CRON_SECRET", "")
    if not secret:
        return False
    return hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {secret}")
