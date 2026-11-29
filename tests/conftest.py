"""Test setup: an isolated temporary database and an offline, generated rate history.

The generated rates exist ONLY inside the test database so tests are deterministic and
need no internet. The real application always uses ECB data.
"""
import os
import tempfile
from datetime import date, timedelta

import numpy as np
import pytest

_tmp = tempfile.mkdtemp()
os.environ["NEXORA_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"

from backend.app import db as dbmod  # noqa: E402
from backend.app.services import market_data as md  # noqa: E402

TEST_CCYS = {"PKR": 300.0, "USD": 1.08, "GBP": 0.85, "JPY": 160.0, "CNY": 7.8, "MXN": 19.0, "INR": 90.0,
             "BRL": 6.0, "CAD": 1.5, "AUD": 1.65, "CHF": 0.95}


def _seed_rates(session):
    rng = np.random.default_rng(1)
    d = date.today() - timedelta(days=3 * 365)
    levels = dict(TEST_CCYS)
    while d <= date.today() - timedelta(days=1):
        if d.weekday() < 5:
            for c in levels:
                levels[c] *= float(np.exp(rng.normal(0, 0.005)))
                session.add(dbmod.FxRate(date=d, currency=c, rate_per_eur=levels[c]))
        d += timedelta(days=1)
    session.commit()


@pytest.fixture(scope="session")
def client():
    md.refresh_rates = lambda db, years=3: {"added_days": 0, "latest": None}  # offline
    md.refresh_secondary = lambda db, time_budget=0: {"PKR": {"added_days": 0, "remaining": 0}}
    dbmod.init_db()
    s = dbmod.SessionLocal()
    if s.query(dbmod.FxRate).count() == 0:
        _seed_rates(s)
    s.close()
    from fastapi.testclient import TestClient
    from backend.app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def demo(client):
    r = client.post("/api/demo/load")
    assert r.status_code == 200
    return r.json()
