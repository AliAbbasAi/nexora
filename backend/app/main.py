"""Jules Intel application entry point.

Run with:  python -m uvicorn backend.app.main:app   (see run.bat / README.md)
Serves the API under /api and the web app from /frontend.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth
from .db import ON_VERCEL, ROOT, SessionLocal, init_db
from .routers import data, fx, liquidity, overview, payments
from .services import market_data as md

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("nexora")
FRONTEND = ROOT / "frontend"

app = FastAPI(title="Jules Intel API", version="1.0.0",
              description="Global financial intelligence & risk management - FX, payments and liquidity.")
for r in (auth.router, overview.router, fx.router, payments.router, liquidity.router, data.router):
    app.include_router(r)


@app.exception_handler(md.MarketDataError)
async def market_error(_: Request, exc: md.MarketDataError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


def _refresh_in_background(secondary_budget: float = 900.0) -> None:
    db = SessionLocal()
    try:
        res = md.refresh_rates(db)
        log.info("ECB rates up to date: %s", res)
        if secondary_budget:
            log.info("Rupee rates: %s", md.refresh_secondary(db, time_budget=secondary_budget))
    except Exception as exc:
        log.warning("Could not refresh rates (using cached data): %s", exc)
    finally:
        db.close()


@app.on_event("startup")
def startup() -> None:
    init_db()
    db = SessionLocal()
    try:
        empty = md.rate_status(db)["latest_date"] is None
    finally:
        db.close()
    if empty:
        _refresh_in_background(secondary_budget=0 if ON_VERCEL else 900)  # first run: ECB rates before anything works
    elif not ON_VERCEL:
        # Locally: top up rates in the background on every start.
        # On Vercel the app is frozen between requests, so the daily cron job does this instead.
        threading.Thread(target=_refresh_in_background, daemon=True).start()


@app.get("/api/cron/refresh-rates", include_in_schema=False)
def cron_refresh_rates(request: Request):
    """Called once a day by Vercel Cron (see vercel.json). Protected by CRON_SECRET."""
    if not auth.cron_authorized(request):
        return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    db = SessionLocal()
    try:
        res = md.refresh_rates(db)
        res["secondary"] = md.refresh_secondary(db, time_budget=35)
        return res
    except md.MarketDataError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=503)
    finally:
        db.close()


@app.middleware("http")
async def no_stale_assets(request: Request, call_next):
    """Make browsers re-validate app files so updates show up without a hard refresh."""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


# Registered last so it runs first: nothing is served without signing in when a password is set.
app.middleware("http")(auth.guard)


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(Path(FRONTEND) / "index.html")
