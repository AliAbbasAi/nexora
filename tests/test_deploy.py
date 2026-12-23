"""Tests for the hosted-deployment features: database URL handling, open access, cron protection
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


def test_site_is_open_without_password(client, monkeypatch):
    """There is no password wall: pages and API calls work without signing in,
    even if an old NEXORA_ACCESS_PASSWORD is still set in the environment."""
    monkeypatch.setenv("NEXORA_ACCESS_PASSWORD", "left-over-value")
    client.cookies.clear()
    assert client.get("/").status_code == 200
    assert client.get("/app").status_code == 200
    assert client.get("/api/status").status_code == 200
    assert "auth_enabled" not in client.get("/api/status").json()
    # old links still land somewhere sensible
    assert client.get("/login", follow_redirects=False).headers["location"] == "/app"
    assert client.get("/logout", follow_redirects=False).headers["location"] == "/"


def test_cron_endpoint_requires_secret(client, monkeypatch):
    url = "/api/cron/refresh-rates"
    monkeypatch.delenv("CRON_SECRET", raising=False)
    assert client.get(url).status_code == 401                       # fails closed with no secret
    monkeypatch.setenv("CRON_SECRET", "s3cr3t-value-for-tests")
    assert client.get(url).status_code == 401
    assert client.get(url, headers={"Authorization": "Bearer wrong"}).status_code == 401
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
