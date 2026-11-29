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
# "/" (the landing page) is public too; it is matched exactly in guard(), since every path starts with "/"
PUBLIC_PATHS = ("/login", "/logout", "/api/cron/", "/api/public/", "/static/")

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
    if not enabled() or path == "/" or path.startswith(PUBLIC_PATHS) or valid_token(request.cookies.get(COOKIE)):
        return await call_next(request)
    if path.startswith("/api/"):
        return JSONResponse({"detail": "Sign in required"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


def _is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "") == "https"


def _page(error: str = "") -> HTMLResponse:
    err = f'<div class="callout bad" style="margin-bottom:16px">{html.escape(error)}</div>' if error else ""
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Log in · Jules Intel</title>
<link rel="stylesheet" href="/static/css/fonts.css"><link rel="stylesheet" href="/static/css/app.css">
<style>
  .login-page {{ min-height: 100vh; display: grid; place-items: center; padding: 24px;
    background-image: linear-gradient(rgba(12,12,12,.065) 1px, transparent 1px), linear-gradient(90deg, rgba(12,12,12,.065) 1px, transparent 1px);
    background-size: 64px 64px; background-position: -1px -1px; }}
  .login-card {{ width: min(400px, 100%); background: var(--surface-0); border: 1px solid var(--ink); }}
  .login-card .brand {{ padding: 16px 24px; border-bottom: 1px solid var(--hairline); }}
  .login-title {{ font: 400 64px/0.95 var(--display); text-transform: uppercase; }}
  .login-back {{ display: inline-block; margin-top: 16px; font: 500 11px/1 var(--mono); text-transform: uppercase; letter-spacing: .04em; color: var(--text-secondary); }}
</style></head>
<body><main class="login-page">
<form method="post" action="/login" class="login-card">
<div class="brand"><div class="brand-mark" aria-hidden="true"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="square"><path d="M15 4v10.5a4.5 4.5 0 0 1-9 0"/></svg></div>
<div><div class="brand-name">Jules Intel</div></div></div>
<div style="padding:32px 24px 24px">
<h1 class="login-title">Log in</h1>
<p class="secondary" style="margin:12px 0 24px">Enter the access password for this project.</p>
{err}<label class="field">Access password<input type="password" name="password" autocomplete="current-password" required autofocus></label>
<button class="btn primary" type="submit" style="width:100%;justify-content:center;margin-top:16px;height:44px">Log in</button>
<a class="login-back" href="/">Back to the Jules Intel page</a>
</div></form></main></body></html>""", status_code=401 if error else 200)


@router.get("/login")
def login_page(request: Request):
    if not enabled() or valid_token(request.cookies.get(COOKIE)):
        return RedirectResponse("/app", status_code=303)
    return _page()


@router.get("/api/public/session")
def session_state(request: Request):
    """Tells the landing page's side panel whether to ask for the password. Reveals nothing else."""
    return {"password_required": enabled(), "signed_in": (not enabled()) or valid_token(request.cookies.get(COOKIE))}


@router.post("/login")
async def login(request: Request, password: str = Form("")):
    # the landing page's side panel asks for a JSON answer; the plain /login page gets redirects
    wants_json = "application/json" in request.headers.get("accept", "")
    if not enabled():
        return JSONResponse({"ok": True, "next": "/app"}) if wants_json else RedirectResponse("/app", status_code=303)
    if not _password_ok(password):
        await asyncio.sleep(1.0)  # slows down password guessing
        if wants_json:
            return JSONResponse({"ok": False, "error": "That password is not right. Check it and try again."}, status_code=401)
        return _page("Incorrect password")
    resp = JSONResponse({"ok": True, "next": "/app"}) if wants_json else RedirectResponse("/app", status_code=303)
    resp.set_cookie(COOKIE, make_token(), max_age=SESSION_SECONDS, httponly=True, samesite="lax",
                    secure=_is_https(request), path="/")
    return resp


@router.get("/logout")
def logout():
    resp = RedirectResponse("/", status_code=303)
    resp.delete_cookie(COOKIE, path="/")
    return resp


def cron_authorized(request: Request) -> bool:
    """Vercel Cron sends 'Authorization: Bearer <CRON_SECRET>'. Fails closed if no secret is set."""
    secret = os.environ.get("CRON_SECRET", "")
    if not secret:
        return False
    return hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {secret}")
