"""Tests for the hosted-deployment features: database URL handling, sign-in, cron protection
and dependency lists. These run locally; they do not need Vercel or a Postgres server."""
import re
import tomllib
from pathlib import Path

import pytest

from backend.app import auth, db as dbmod

ROOT = Path(__file__).resolve().parents[1]


def test_postgres_urls_are_normalised():
    n = dbmod.normalize_database_url
    assert n("postgres://u:p@h:5432/d?sslmode=require") == "postgresql+psycopg://u:p@h:5432/d?sslmode=require"
    assert n("postgresql://u:p@h/d") == "postgresql+psycopg://u:p@h/d"
    assert n("postgresql+psycopg://u:p@h/d") == "postgresql+psycopg://u:p@h/d"
    assert n("sqlite:///x.db") == "sqlite:///x.db"


def test_vercel_without_database_fails_loudly(monkeypatch):
    monkeypatch.setattr(dbmod, "ON_VERCEL", True)
    for name in dbmod.DATABASE_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="NEXORA_DATABASE_URL"):
        dbmod._database_url()


def test_login_is_off_without_password(client, monkeypatch):
    monkeypatch.delenv("NEXORA_ACCESS_PASSWORD", raising=False)
    assert client.get("/api/status").status_code == 200
    assert client.get("/api/status").json()["auth_enabled"] is False


def test_login_flow(client, monkeypatch):
    monkeypatch.setenv("NEXORA_ACCESS_PASSWORD", "correct horse battery staple")
    client.cookies.clear()
    try:
        assert client.get("/api/status").status_code == 401
        assert client.get("/").status_code == 200  # the landing page is public
        r = client.get("/app", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login"
        assert client.get("/api/public/pulse").status_code == 200  # public market number only
        assert client.get("/docs", follow_redirects=False).status_code == 303  # API docs protected too
        assert client.get("/login").status_code == 200
        assert client.get("/static/css/app.css").status_code == 200  # login page styling is public

        bad = client.post("/login", data={"password": "wrong"}, follow_redirects=False)
        assert bad.status_code == 401 and auth.COOKIE not in bad.cookies

        ok = client.post("/login", data={"password": "correct horse battery staple"}, follow_redirects=False)
        assert ok.status_code == 303 and auth.COOKIE in ok.cookies
        cookie_header = ok.headers["set-cookie"].lower()
        assert "httponly" in cookie_header and "samesite=lax" in cookie_header
        assert client.get("/api/status").json()["auth_enabled"] is True

        client.get("/logout", follow_redirects=False)
        client.cookies.clear()
        assert client.get("/api/status").status_code == 401
    finally:
        client.cookies.clear()


def test_side_panel_login(client, monkeypatch):
    """The landing page's side panel logs in with a JSON request and goes straight to the app."""
    monkeypatch.setenv("NEXORA_ACCESS_PASSWORD", "panel-test-password")
    client.cookies.clear()
    js = {"Accept": "application/json"}
    try:
        assert client.get("/api/public/session").json() == {"password_required": True, "signed_in": False}
        bad = client.post("/login", data={"password": "nope"}, headers=js)
        assert bad.status_code == 401 and bad.json()["ok"] is False and auth.COOKIE not in bad.cookies
        ok = client.post("/login", data={"password": "panel-test-password"}, headers=js)
        assert ok.status_code == 200 and ok.json() == {"ok": True, "next": "/app"} and auth.COOKIE in ok.cookies
        assert client.get("/api/public/session").json()["signed_in"] is True
        assert client.get("/app").status_code == 200
    finally:
        client.cookies.clear()


def test_tampered_or_expired_session_is_rejected(monkeypatch):
    monkeypatch.setenv("NEXORA_ACCESS_PASSWORD", "pw-one")
    good = auth.make_token()
    assert auth.valid_token(good)
    exp, sig = good.split(".")
    assert not auth.valid_token(f"{int(exp) + 999}.{sig}")          # extended expiry
    assert not auth.valid_token(auth.make_token(now=0))             # expired
    monkeypatch.setenv("NEXORA_ACCESS_PASSWORD", "pw-two")
    assert not auth.valid_token(good)                               # password changed -> signed out


def test_cron_endpoint_requires_secret(client, monkeypatch):
    url = "/api/cron/refresh-rates"
    monkeypatch.delenv("CRON_SECRET", raising=False)
    assert client.get(url).status_code == 401                       # fails closed with no secret
    monkeypatch.setenv("CRON_SECRET", "s3cr3t-value-for-tests")
    assert client.get(url).status_code == 401
    assert client.get(url, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get(url, headers={"Authorization": "Bearer s3cr3t-value-for-tests"}).status_code == 200
    # cron works even when sign-in is on (Vercel's scheduler has no session cookie)
    monkeypatch.setenv("NEXORA_ACCESS_PASSWORD", "pw")
    client.cookies.clear()
    assert client.get(url, headers={"Authorization": "Bearer s3cr3t-value-for-tests"}).status_code == 200


def _reqs(lines):
    out = set()
    for line in lines:
        line = line.split("#")[0].strip()
        if line and not line.startswith("-r"):
            out.add(re.sub(r"\s+", "", line).replace('"', "'").lower())
    return out


def test_requirements_and_pyproject_match():
    req = _reqs((ROOT / "requirements.txt").read_text().splitlines())
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    deps = _reqs(pyproject["project"]["dependencies"])
    assert req == deps
    assert pyproject["tool"]["vercel"]["entrypoint"] == "backend.app.main:app"
    assert not any(d.startswith("pytest") for d in req), "test tools must not ship to production"


def test_database_url_from_vercel_integration(monkeypatch):
    for name in dbmod.DATABASE_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@h/d")
    assert dbmod._database_url() == "postgresql+psycopg://u:p@h/d"
    monkeypatch.setenv("NEXORA_DATABASE_URL", "postgresql://x:y@z/w")  # explicit setting wins
    assert dbmod._database_url() == "postgresql+psycopg://x:y@z/w"
