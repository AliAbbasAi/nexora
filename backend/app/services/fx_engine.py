"""FX Intelligence engine.

All risk numbers are computed from *real* ECB rate history applied to the user's
exposures. Methods are standard and documented in each function so results can be
audited:

* Exposure      - net position per currency = receivables + payables + cash + hedges
* Value-at-Risk - historical simulation (actual past daily/10-day moves re-applied to
                  today's positions) and a parametric (variance-covariance) cross-check
* Forecasting   - several simple statistical models are back-tested on the pair's own
                  history; the error of each model is reported next to the naive
                  "no change" benchmark. FX rates are close to a random walk, so the
                  honest outcome is often that no model beats "no change". We show that.
* Stress tests  - hypothetical shocks plus historical replays of the worst real periods
* Hedging       - Monte Carlo by resampling real historical days (keeps correlations)
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from ..db import BankAccount, CashFlow, Exposure, Hedge
from . import market_data as md

# 0.80 -> two-sided 80% band; 0.95 / 0.99 -> one-sided VaR quantiles
Z = {0.80: 1.2816, 0.95: 1.6449, 0.99: 2.3263}

EM_CURRENCIES = {"BRL", "MXN", "ZAR", "TRY", "INR", "IDR", "KRW", "PHP", "THB", "MYR",
                 "HUF", "PLN", "CZK", "RON", "CNY", "ILS"}
SAFE_HAVENS = {"JPY", "CHF"}


# --------------------------------------------------------------------- exposure
def cash_balances_by_currency(db: Session) -> dict[str, float]:
    today = date.today()
    out: dict[str, float] = {}
    for acc in db.query(BankAccount).all():
        booked = sum(f.amount for f in acc.flows if not f.is_scheduled and f.date <= today)
        out[acc.currency] = out.get(acc.currency, 0.0) + acc.opening_balance + booked
    return out


def exposure_table(db: Session, base: str, include_cash: bool) -> dict:
    rows: dict[str, dict] = {}

    def row(c: str) -> dict:
        return rows.setdefault(c, {"currency": c, "receivables": 0.0, "payables": 0.0,
                                   "forecast": 0.0, "cash": 0.0, "hedges": 0.0})

    for e in db.query(Exposure).all():
        r = row(e.currency)
        if e.category == "receivable":
            r["receivables"] += e.amount
        elif e.category == "payable":
            r["payables"] += e.amount
        else:
            r["forecast"] += e.amount
    for h in db.query(Hedge).all():
        row(h.currency)["hedges"] += h.amount
    if include_cash:
        for c, bal in cash_balances_by_currency(db).items():
            row(c)["cash"] += bal

    rows.pop(base, None)  # base-currency items carry no FX risk
    if not rows:
        return {"base": base, "rows": [], "totals": {}, "as_of": None}

    spot = md.spot_in_base(db, list(rows), base)
    gross_total = 0.0
    for c, r in rows.items():
        r["gross"] = r["receivables"] + r["payables"] + r["forecast"] + r["cash"]
        r["net"] = r["gross"] + r["hedges"]
        r["spot"] = spot[c]  # value of 1 unit in base
        r["net_base"] = r["net"] * spot[c]
        r["gross_base"] = r["gross"] * spot[c]
        r["hedge_ratio"] = (min(1.0, abs(r["hedges"]) / abs(r["gross"])) if r["gross"] and np.sign(r["hedges"]) == -np.sign(r["gross"]) else 0.0)
        gross_total += abs(r["net_base"])
    for r in rows.values():
        r["share"] = abs(r["net_base"]) / gross_total if gross_total else 0.0
    ordered = sorted(rows.values(), key=lambda r: -abs(r["net_base"]))
    as_of = str(md.eur_frame(db).index[-1].date())
    totals = {
        "net_long_base": sum(r["net_base"] for r in ordered if r["net_base"] > 0),
        "net_short_base": sum(r["net_base"] for r in ordered if r["net_base"] < 0),
        "abs_net_base": gross_total,
        "hedged_base": sum(abs(r["hedges"]) * r["spot"] for r in ordered),
    }
    return {"base": base, "rows": ordered, "totals": totals, "as_of": as_of}


def _positions(db: Session, base: str, include_cash: bool) -> tuple[pd.Series, dict]:
    table = exposure_table(db, base, include_cash)
    pos = pd.Series({r["currency"]: r["net_base"] for r in table["rows"] if abs(r["net_base"]) > 0}, dtype=float)
    return pos, table


def _log_returns(db: Session, currencies: list[str], base: str, lookback: int, horizon: int = 1) -> pd.DataFrame:
    vals = md.value_in_base(db, currencies, base).dropna()
    lr = np.log(vals).diff(horizon).dropna()
    return lr.tail(lookback)


# --------------------------------------------------------------------- risk
def risk_report(db: Session, base: str, include_cash: bool, lookback: int) -> dict:
    pos, table = _positions(db, base, include_cash)
    if pos.empty:
        return {"empty": True, "message": "No foreign-currency exposure recorded yet."}
    ccys = list(pos.index)
    r1 = _log_returns(db, ccys, base, lookback, 1)
    r10 = _log_returns(db, ccys, base, lookback, 10)
    pnl1 = (np.expm1(r1) * pos).sum(axis=1)
    pnl10 = (np.expm1(r10) * pos).sum(axis=1)

    def hist(p: pd.Series, q: float) -> tuple[float, float]:
        cut = np.quantile(p, 1 - q)
        return float(-cut), float(-p[p <= cut].mean())

    cov = r1.cov()
    w = pos.values
    port_sd = float(np.sqrt(w @ cov.values @ w))
    marginal = cov.values @ w / port_sd if port_sd else np.zeros_like(w)
    contrib = w * marginal * Z[0.95]  # component VaR (sums to parametric VaR)

    vol_ann = r1.std() * np.sqrt(252)
    per_ccy = []
    for i, c in enumerate(ccys):
        stand_alone = abs(pos[c]) * r1[c].std() * Z[0.95]
        per_ccy.append({
            "currency": c,
            "net_base": float(pos[c]),
            "vol_annual": float(vol_ann[c]),
            "var95_1d_standalone": float(stand_alone),
            "var95_1d_contribution": float(contrib[i]),
            "worst_day_move": float(np.expm1(r1[c].min())),
            "best_day_move": float(np.expm1(r1[c].max())),
        })
    per_ccy.sort(key=lambda x: -abs(x["var95_1d_contribution"]))
    corr = r1.corr().round(3)

    h95, es95 = hist(pnl1, 0.95)
    h99, es99 = hist(pnl1, 0.99)
    h95_10, es95_10 = hist(pnl10, 0.95)
    h99_10, _ = hist(pnl10, 0.99)
    hist_counts, edges = np.histogram(pnl1, bins=40)
    diversification = 1 - (Z[0.95] * port_sd) / sum(x["var95_1d_standalone"] for x in per_ccy) if per_ccy else 0

    return {
        "base": base,
        "as_of": table["as_of"],
        "lookback_days": int(len(r1)),
        "history_from": str(r1.index[0].date()),
        "history_to": str(r1.index[-1].date()),
        "exposure_abs_base": table["totals"]["abs_net_base"],
        "var": {
            "hist_95_1d": h95, "hist_99_1d": h99, "es_95_1d": es95, "es_99_1d": es99,
            "hist_95_10d": h95_10, "hist_99_10d": h99_10, "es_95_10d": es95_10,
            "param_95_1d": Z[0.95] * port_sd, "param_99_1d": Z[0.99] * port_sd,
        },
        "diversification_benefit": float(diversification),
        "per_currency": per_ccy,
        "correlation": {"currencies": ccys, "matrix": corr.values.tolist()},
        "pnl_histogram": {"counts": hist_counts.tolist(), "edges": edges.tolist()},
        "method_note": ("Historical simulation: the last {n} real daily ECB moves (and overlapping 10-day moves) are "
                        "applied to today's net positions. VaR 95% = loss exceeded on 5% of those historical days. "
                        "ES = average loss on those worst days. Parametric VaR is a normal-distribution cross-check.").format(n=len(r1)),
    }


# --------------------------------------------------------------------- forecasting
def _business_days(start: pd.Timestamp, n: int) -> list[str]:
    return [d.date().isoformat() for d in pd.bdate_range(start + pd.Timedelta(days=1), periods=n)]


def _model_forecasts(x: np.ndarray, h: int) -> dict[str, np.ndarray]:
    """x = log price history (1-D). Returns a path of h future log prices per model."""
    last = x[-1]
    r = np.diff(x)
    out = {"naive": np.full(h, last)}
    out["drift"] = last + r.mean() * np.arange(1, h + 1)
    # AR(1) on daily returns: r_t = a + b r_{t-1}
    if len(r) > 30:
        b, a = np.polyfit(r[:-1], r[1:], 1)
        b = float(np.clip(b, -0.99, 0.99))
        path, prev, lvl = [], r[-1], last
        for _ in range(h):
            prev = a + b * prev
            lvl += prev
            path.append(lvl)
        out["momentum_ar1"] = np.array(path)
    # Mean reversion: AR(1) on log level (Ornstein-Uhlenbeck discretisation)
    if len(x) > 60:
        phi, c = np.polyfit(x[:-1], x[1:], 1)
        phi = float(np.clip(phi, 0.0, 0.9999))
        path, lvl = [], last
        for _ in range(h):
            lvl = c + phi * lvl
            path.append(lvl)
        out["mean_reversion"] = np.array(path)
    return out


MODEL_LABELS = {
    "naive": "No-change (random walk) benchmark",
    "drift": "Trend / drift",
    "momentum_ar1": "Momentum AR(1) on daily returns",
    "mean_reversion": "Mean reversion to long-run level",
}


def _ewma_vol(r: np.ndarray, lam: float = 0.94) -> float:
    v = np.var(r[:30]) if len(r) > 30 else np.var(r)
    for x in r:
        v = lam * v + (1 - lam) * x * x
    return float(np.sqrt(v))


def forecast_pair(db: Session, pair_base: str, pair_quote: str, horizon: int = 20,
                  fit_window: int = 250, n_origins: int = 60) -> dict:
    s = md.pair_series(db, pair_base, pair_quote).dropna()
    s = s[~s.index.duplicated()]
    x = np.log(s.values)
    if len(x) < fit_window + horizon + 20:
        fit_window = max(60, len(x) - horizon - n_origins - 5)

    # --- rolling-origin backtest (every 3rd day, most recent n_origins)
    errors: dict[str, list[float]] = {}
    hits: dict[str, list[int]] = {}
    coverage = []
    last_origin = len(x) - horizon - 1
    origins = [o for o in range(last_origin, fit_window, -3)][:n_origins]
    for o in origins:
        hist_x = x[o - fit_window:o + 1]
        actual = x[o + horizon]
        fc = _model_forecasts(hist_x, horizon)
        for m, path in fc.items():
            errors.setdefault(m, []).append(abs(np.exp(path[-1]) - np.exp(actual)))
            if m != "naive":
                hits.setdefault(m, []).append(int(np.sign(path[-1] - hist_x[-1]) == np.sign(actual - hist_x[-1])))
        vol = _ewma_vol(np.diff(hist_x))
        band = Z[0.80] * vol * np.sqrt(horizon)
        coverage.append(int(abs(actual - hist_x[-1]) <= band))

    naive_mae = float(np.mean(errors["naive"]))
    backtest = []
    for m, e in errors.items():
        mae = float(np.mean(e))
        backtest.append({
            "model": m, "label": MODEL_LABELS[m],
            "mae": mae, "rmse": float(np.sqrt(np.mean(np.square(e)))),
            "skill_vs_naive": 1 - mae / naive_mae if naive_mae else 0.0,
            "direction_hit_rate": float(np.mean(hits[m])) if m in hits else None,
        })
    backtest.sort(key=lambda b: b["mae"])
    best = backtest[0]["model"]
    # Only prefer a model over the benchmark if it beats it by a meaningful margin (>2%).
    chosen = best if best != "naive" and backtest[0]["skill_vs_naive"] > 0.02 else "naive"

    hist_x = x[-(fit_window + 1):]
    paths = _model_forecasts(hist_x, horizon)
    vol = _ewma_vol(np.diff(x[-fit_window:]))
    k = np.arange(1, horizon + 1)
    centre = paths[chosen]
    dates = _business_days(s.index[-1], horizon)
    history = s.tail(180)
    return {
        "pair": f"{pair_base}/{pair_quote}",
        "meaning": f"Units of {pair_quote} per 1 {pair_base}",
        "last_date": str(s.index[-1].date()),
        "last_rate": float(s.iloc[-1]),
        "horizon_days": horizon,
        "history": {"dates": [d.date().isoformat() for d in history.index], "values": history.round(6).tolist()},
        "forecast": {
            "dates": dates,
            "model": chosen,
            "model_label": MODEL_LABELS[chosen],
            "centre": np.exp(centre).round(6).tolist(),
            "lo80": np.exp(centre - Z[0.80] * vol * np.sqrt(k)).round(6).tolist(),
            "hi80": np.exp(centre + Z[0.80] * vol * np.sqrt(k)).round(6).tolist(),
            "lo95": np.exp(centre - 1.96 * vol * np.sqrt(k)).round(6).tolist(),
            "hi95": np.exp(centre + 1.96 * vol * np.sqrt(k)).round(6).tolist(),
            "all_models": {m: np.exp(p).round(6).tolist() for m, p in paths.items()},
        },
        "daily_vol": vol,
        "annual_vol": vol * np.sqrt(252),
        "backtest": {
            "origins": len(origins),
            "fit_window": fit_window,
            "horizon": horizon,
            "results": backtest,
            "band80_coverage": float(np.mean(coverage)) if coverage else None,
            "chosen_reason": (f"{MODEL_LABELS[chosen]} selected: it had the lowest back-tested error." if chosen != "naive"
                              else "No model beat the no-change benchmark by more than 2% in back-testing, so the "
                                   "forecast centre is today's rate. The range (bands) is the useful output."),
        },
    }


# --------------------------------------------------------------------- stress testing
def scenario_library(currencies: list[str]) -> list[dict]:
    lib = [
        {"id": "base_up_10", "name": "Base currency strengthens 10%", "kind": "hypothetical",
         "description": "Every foreign currency loses 10% of its value against your base currency.",
         "shocks": {c: -0.10 for c in currencies}},
        {"id": "base_down_10", "name": "Base currency weakens 10%", "kind": "hypothetical",
         "description": "Every foreign currency gains 10% against your base currency.",
         "shocks": {c: 0.10 for c in currencies}},
        {"id": "em_selloff", "name": "Emerging-market sell-off", "kind": "hypothetical",
         "description": "Emerging-market currencies fall 15%; developed-market currencies unchanged.",
         "shocks": {c: (-0.15 if c in EM_CURRENCIES else 0.0) for c in currencies}},
        {"id": "risk_off", "name": "Risk-off / safe-haven rally", "kind": "hypothetical",
         "description": "JPY and CHF gain 8%, emerging markets fall 10%, others fall 3%.",
         "shocks": {c: (0.08 if c in SAFE_HAVENS else -0.10 if c in EM_CURRENCIES else -0.03) for c in currencies}},
    ]
    return lib


def stress_test(db: Session, base: str, include_cash: bool, lookback: int, custom: dict | None = None) -> dict:
    pos, table = _positions(db, base, include_cash)
    if pos.empty:
        return {"empty": True, "message": "No foreign-currency exposure recorded yet."}
    ccys = list(pos.index)
    results = []
    for sc in scenario_library(ccys):
        results.append(_apply(sc, pos))

    # Historical replays from real data
    vals = md.value_in_base(db, ccys, base).dropna().tail(max(lookback, 260) + 25)
    for window, label in ((1, "day"), (5, "week"), (20, "month (20 trading days)")):
        moves = vals.pct_change(window).dropna()
        pnl = (moves * pos).sum(axis=1)
        worst = pnl.idxmin()
        start = vals.index[vals.index.get_loc(worst) - window]
        results.append(_apply({
            "id": f"hist_worst_{window}", "kind": "historical",
            "name": f"Worst real {label} for this portfolio",
            "description": f"Actual ECB moves from {start.date()} to {worst.date()} applied to today's positions.",
            "shocks": moves.loc[worst].to_dict(),
        }, pos))
    if custom:
        results.append(_apply({"id": "custom", "kind": "custom", "name": "Custom scenario",
                               "description": "Your own shocks.",
                               "shocks": {c: float(custom.get(c, 0.0)) for c in ccys}}, pos))
    return {"base": base, "as_of": table["as_of"], "currencies": ccys,
            "positions": pos.round(2).to_dict(), "scenarios": results}


def _apply(sc: dict, pos: pd.Series) -> dict:
    impacts = {c: float(pos[c] * sc["shocks"].get(c, 0.0)) for c in pos.index}
    return {**sc, "shocks": {c: float(sc["shocks"].get(c, 0.0)) for c in pos.index},
            "impact_by_currency": impacts, "total_impact": float(sum(impacts.values()))}


# --------------------------------------------------------------------- hedging simulation
def hedge_simulation(db: Session, base: str, include_cash: bool, lookback: int, horizon: int,
                     hedge_ratios: dict[str, float], carry: dict[str, float], n_sims: int = 5000,
                     seed: int = 7) -> dict:
    """Monte Carlo of FX P&L over `horizon` business days, with and without additional
    forward hedges. Paths are built by resampling whole real historical days (so
    cross-currency correlations are preserved).

    carry[c] = annual cost (+) or benefit (-) of hedging c, as a fraction (e.g. 0.02 = 2%).
    It defaults to 0 because forward points depend on interest rates that Jules Intel does not
    download; users should enter their bank's forward points as an annual %.
    """
    pos, table = _positions(db, base, include_cash)
    if pos.empty:
        return {"empty": True, "message": "No foreign-currency exposure recorded yet."}
    ccys = list(pos.index)
    r = _log_returns(db, ccys, base, lookback, 1).values
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(r), size=(n_sims, horizon))
    cum = r[idx].sum(axis=1)  # (n_sims, n_ccy) cumulative log moves
    move = np.expm1(cum)
    w = pos.values
    ratios = np.array([float(np.clip(hedge_ratios.get(c, 0.0), 0, 1)) for c in ccys])
    costs = np.array([float(carry.get(c, 0.0)) for c in ccys])

    def run(rat: np.ndarray) -> tuple[np.ndarray, float]:
        hedge_cost = float(np.sum(np.abs(w) * rat * costs) * horizon / 252)
        return move @ (w * (1 - rat)) - hedge_cost, hedge_cost

    unhedged, _ = run(np.zeros_like(ratios))
    hedged, cost = run(ratios)

    def stats(p: np.ndarray) -> dict:
        return {"mean": float(p.mean()), "std": float(p.std()),
                "var95": float(-np.quantile(p, 0.05)), "var99": float(-np.quantile(p, 0.01)),
                "es95": float(-p[p <= np.quantile(p, 0.05)].mean()),
                "p05": float(np.quantile(p, 0.05)), "p95": float(np.quantile(p, 0.95)),
                "worst": float(p.min()), "best": float(p.max())}

    lo, hi = float(min(unhedged.min(), hedged.min())), float(max(unhedged.max(), hedged.max()))
    bins = np.linspace(lo, hi, 41)
    frontier = []
    for k in range(0, 11):
        p, c = run(np.full_like(ratios, k / 10))
        frontier.append({"ratio": k / 10, "var95": float(-np.quantile(p, 0.05)), "std": float(p.std()), "cost": c})

    s_u, s_h = stats(unhedged), stats(hedged)
    return {
        "base": base, "horizon_days": horizon, "simulations": n_sims, "lookback_days": int(len(r)),
        "currencies": ccys, "positions": pos.round(2).to_dict(),
        "ratios": dict(zip(ccys, ratios.tolist())), "carry": dict(zip(ccys, costs.tolist())),
        "unhedged": s_u, "hedged": s_h, "hedge_cost": cost,
        "var95_reduction": (1 - s_h["var95"] / s_u["var95"]) if s_u["var95"] > 0 else 0.0,
        "histogram": {"edges": bins.tolist(),
                      "unhedged": np.histogram(unhedged, bins)[0].tolist(),
                      "hedged": np.histogram(hedged, bins)[0].tolist()},
        "frontier": frontier,
        "method_note": (f"{n_sims:,} simulated {horizon}-day paths built by resampling real daily ECB moves from the "
                        f"last {len(r)} trading days. Additional hedges are modelled as forwards on top of hedges "
                        "already booked. Hedging cost uses the annual carry you enter (default 0%)."),
    }
