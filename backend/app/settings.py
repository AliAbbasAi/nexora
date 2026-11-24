"""User-editable settings stored in the database, with safe defaults."""
from __future__ import annotations

import json

from sqlalchemy.orm import Session

from .db import Setting

DEFAULTS: dict = {
    "base_currency": "USD",          # reporting currency for all totals
    "approval_threshold": 10000.0,   # payments at/above this (in base currency) need extra approval
    "risk_lookback_days": 500,       # business days of real rate history used for FX risk
    "liquidity_buffer": 0.0,         # company-wide minimum cash (base currency); 0 = use account minimums only
    "include_cash_in_fx": True,      # treat foreign-currency bank balances as FX exposure
}


def get_settings(db: Session) -> dict:
    out = dict(DEFAULTS)
    for row in db.query(Setting).all():
        if row.key in DEFAULTS:
            out[row.key] = json.loads(row.value)
    return out


def update_settings(db: Session, changes: dict) -> dict:
    for key, value in changes.items():
        if key not in DEFAULTS:
            raise ValueError(f"Unknown setting: {key}")
        expected = type(DEFAULTS[key])
        if expected is float:
            value = float(value)
        elif expected is int:
            value = int(value)
        elif expected is bool:
            value = bool(value)
        elif expected is str:
            value = str(value).upper().strip()
        row = db.get(Setting, key)
        if row is None:
            db.add(Setting(key=key, value=json.dumps(value)))
        else:
            row.value = json.dumps(value)
    db.commit()
    return get_settings(db)
