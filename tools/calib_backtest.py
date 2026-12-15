"""Walk-forward backtest of the bias correction and the forecast spread (sigma).

Replays every scored snapshot in data/dewpoint.db: for each forecast it learns the bias only
from days that had settled before that run, re-prices the Kalshi brackets with the candidate
settings, and scores against the settled value. Same snapshot selection and scoring as
engine.score() (first priced snapshot per city/kind/date/lead, event-summed Brier).

    python tools/calib_backtest.py            # summary table
    python tools/calib_backtest.py --detail   # plus per-day mean error by scheme
"""
import datetime as dt
import json
import math
import os
import sqlite3
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dewpoint.model import integer_pmf, sameday_low_pmf, bracket_prob, in_bracket  # noqa: E402
from dewpoint.config import SAMEDAY_LOW_OFFSET_PMF, SAMEDAY_LOW_REST_SHIFT_F, BIAS_WINDOW_DAYS  # noqa: E402

DB = os.environ.get("DEWPOINT_DB") or os.path.join(os.path.dirname(__file__), "..", "data", "dewpoint.db")


def load():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    fcs = con.execute(
        """SELECT f.*, s.value AS actual FROM forecasts f
           JOIN settlements s ON s.city=f.city AND s.date=f.target_date AND s.kind=f.kind
           WHERE f.id IN (SELECT MIN(id) FROM forecasts GROUP BY city, kind, target_date, lead)
             AND f.mu_raw IS NOT NULL""").fetchall()
    # scored set: first snapshot with a live market (as engine.score)
    scored_ids = {r[0] for r in con.execute(
        """SELECT MIN(id) FROM forecasts x WHERE EXISTS (SELECT 1 FROM brackets b
           WHERE b.forecast_id = x.id AND b.market_p IS NOT NULL)
           GROUP BY city, kind, target_date, lead""")}
    scored = con.execute(
        """SELECT f.*, s.value AS actual FROM forecasts f
           JOIN settlements s ON s.city=f.city AND s.date=f.target_date AND s.kind=f.kind
           WHERE f.mu_raw IS NOT NULL""").fetchall()
    scored = [dict(r) for r in scored if r["id"] in scored_ids]
    for f in scored:
        f["brs"] = [dict(b) for b in con.execute(
            "SELECT lo, hi, model_p, market_p, yes_bid, yes_ask FROM brackets WHERE forecast_id=?", (f["id"],))]
    train = [dict(city=r["city"], kind=r["kind"], lead=r["lead"],
                  date=dt.date.fromisoformat(r["target_date"]), err=r["actual"] - r["mu_raw"],
                  z=(r["actual"] - r["mu"]) / r["sigma"])
             for r in fcs]
    return train, scored


def run_date(f):
    return dt.date.fromisoformat(f["run_ts"][:10])


# ---------- bias schemes ----------

def bias_ew(train, f, half_life=None, window=BIAS_WINDOW_DAYS, pool_n=4.0, city_n=10.0, cap=4.0, pool_leads=False):
    """Pooled lean + shrunk per-city part, with optional exponential recency weights.
    half_life=None reproduces the engine's current flat window. Only uses days settled before
    the run (target_date < run date)."""
    rd = run_date(f)
    rows = [t for t in train if t["kind"] == f["kind"]
            and (pool_leads or t["lead"] == f["lead"])
            and t["date"] < rd and (rd - t["date"]).days <= window]
    if not rows:
        return 0.0
    w = [1.0 if half_life is None else 0.5 ** (((rd - t["date"]).days - 1) / half_life) for t in rows]
    pooled = sum(wi * t["err"] for wi, t in zip(w, rows)) / (sum(w) + pool_n)
    own = [(wi, t["err"] - pooled) for wi, t in zip(w, rows) if t["city"] == f["city"]]
    city = sum(wi * e for wi, e in own) / (sum(wi for wi, _ in own) + city_n) if own else 0.0
    return max(-cap, min(cap, pooled + city))


def sigma_scale(train, f, prior_n=40.0, window=30, lo=0.75, hi=1.25, per_city_n=None):
    """Walk-forward spread calibration: RMS of past standardized errors (actual - logged mu)
    / raw sigma for this kind and lead, shrunk toward 1 with prior_n pseudo-forecasts."""
    rd = run_date(f)
    rows = [t for t in train if t["kind"] == f["kind"] and t["lead"] == f["lead"]
            and t["date"] < rd and (rd - t["date"]).days <= window]
    s2 = (sum(t["z"] ** 2 for t in rows) + prior_n) / (len(rows) + prior_n)
    if per_city_n:
        own = [t["z"] ** 2 for t in rows if t["city"] == f["city"]]
        s2 = (sum(own) + per_city_n * s2) / (len(own) + per_city_n)
    return max(lo, min(hi, math.sqrt(s2)))


# ---------- scoring ----------

def fee_cents(price_cents):
    p = price_cents / 100
    return math.ceil(7 * p * (1 - p) * 100) / 100  # same as engine.kalshi_fee_cents


def pmf_default(f, mu, sd):
    bound = f["obs_max_so_far"]
    return integer_pmf(mu, sd, obs_floor=bound if f["kind"] == "high" else None,
                       obs_ceiling=bound if f["kind"] == "low" else None)


def pmf_sameday_low(offset_pmf=SAMEDAY_LOW_OFFSET_PMF, shift=SAMEDAY_LOW_REST_SHIFT_F):
    def fn(f, mu, sd):
        if f["kind"] == "low" and f["obs_max_so_far"] is not None:
            return sameday_low_pmf(mu, sd, f["obs_max_so_far"], offset_pmf, shift)
        return pmf_default(f, mu, sd)
    return fn


def score(scored, bias_fn, sigma_fn, pmf_fn=pmf_default, edge_min=0.05):
    agg = defaultdict(lambda: defaultdict(float))
    for f in scored:
        brs = f["brs"]
        outcome = [1 if in_bracket(f["actual"], b["lo"], b["hi"]) else 0 for b in brs]
        if not brs or sum(outcome) != 1 or any(b["market_p"] is None for b in brs):
            continue
        mu = f["mu_raw"] + bias_fn(f)
        sd = sigma_fn(f)
        pmf = pmf_fn(f, mu, sd)
        ps = [bracket_prob(pmf, b["lo"], b["hi"]) for b in brs]
        win = outcome.index(1)
        bm = sum((p - o) ** 2 for p, o in zip(ps, outcome))
        bk = sum((b["market_p"] - o) ** 2 for b, o in zip(brs, outcome))
        pnl = 0.0
        for p, b, o in zip(ps, brs, outcome):
            ask, bid = b["yes_ask"], b["yes_bid"]
            if ask and 0 < ask < 100 and p - ask / 100 >= edge_min:
                pnl += o * 100 - ask - fee_cents(ask)
            elif bid and 0 < bid < 100 and (1 - p) - (100 - bid) / 100 >= edge_min:
                pnl += (1 - o) * 100 - (100 - bid) - fee_cents(100 - bid)
        for key in ("ALL", f"{f['kind']} L{f['lead']}"):
            a = agg[key]
            a["n"] += 1
            a["brier"] += bm
            a["mkt"] += bk
            a["ll"] += -math.log(max(ps[win], 1e-4))
            a["err"] += f["actual"] - mu
            a["abs"] += abs(f["actual"] - mu)
            a["maxp"] = max(a["maxp"], max(ps))
            a["beat"] += int(bm < bk)
            a["pnl"] += pnl / 100
    return agg


def fmt(agg, keys):
    out = []
    for k in keys:
        a = agg.get(k)
        if not a or not a["n"]:
            out.append(f"{'-':>27}")
            continue
        n = a["n"]
        out.append(f"{a['brier']/n:.3f} {a['ll']/n:.2f} {a['err']/n:+.2f} {a['abs']/n:.2f}")
    return " | ".join(out)


KEYS = ["ALL", "high L0", "high L1", "low L0", "low L1"]


def main():
    train, scored = load()
    stored_sigma = lambda f: f["sigma"]
    print(f"{len(scored)} scored snapshots, {len(train)} settled forecasts for training\n")
    mk = score(scored, lambda f: f["bias"] or 0.0, stored_sigma)
    print("market Brier: " + "  ".join(f"{k} {mk[k]['mkt']/mk[k]['n']:.3f} (n={int(mk[k]['n'])})" for k in KEYS))
    print("\ncolumns per group: Brier  logloss  mean err  MAE\n")
    print(f"{'scheme':<34}" + " | ".join(f"{k:^27}" for k in KEYS))

    def row(name, bfn, sfn=stored_sigma):
        print(f"{name:<34}" + fmt(score(scored, bfn, sfn), KEYS))

    row("as logged (live bias)", lambda f: f["bias"] or 0.0)
    row("no bias", lambda f: 0.0)
    row(f"current: flat {BIAS_WINDOW_DAYS}d, n0 4/10", lambda f: bias_ew(train, f))
    row("previous: flat 30d", lambda f: bias_ew(train, f, window=30))
    for hl in (1, 2, 3, 5):
        for pn in (2, 4, 8):
            row(f"half-life {hl}d, pool n0 {pn}", lambda f, hl=hl, pn=pn: bias_ew(train, f, half_life=hl, pool_n=pn))
    row("half-life 2d, n0 4, leads pooled", lambda f: bias_ew(train, f, half_life=2, pool_leads=True))
    row("half-life 3d, n0 4, cap 2.5", lambda f: bias_ew(train, f, half_life=3, cap=2.5))
    row("half-life 3d, n0 4, x0.75", lambda f: 0.75 * bias_ew(train, f, half_life=3))

    print("\nsigma scaling (bias = current scheme)")
    cur = lambda f: bias_ew(train, f)
    for k in (0.7, 0.8, 0.9, 1.0, 1.1):
        row(f"sigma x{k}", cur, lambda f, k=k: f["sigma"] * k)
    print("\nsigma scaling (bias = half-life 3d, n0 4)")
    hb = lambda f: bias_ew(train, f, half_life=3)
    for k in (0.7, 0.8, 0.9, 1.0):
        row(f"sigma x{k}", hb, lambda f, k=k: f["sigma"] * k)

    print("\nlearned sigma scale per kind/lead, walk-forward (bias = current scheme)")
    for n0 in (10, 40):
        row(f"learned scale, prior n {n0}", cur, lambda f, n0=n0: f["sigma"] * sigma_scale(train, f, prior_n=n0))
    row("learned scale + per-city (n 20)", cur, lambda f: f["sigma"] * sigma_scale(train, f, per_city_n=20))

    print("\nsame-day lows: observed morning low + rest-of-day forecast (bias = current scheme)")

    def row_pmf(name, pmf_fn, subset=scored):
        a = score(subset, cur, stored_sigma, pmf_fn)
        print(f"{name:<34}" + fmt(a, KEYS) + f"   paper P&L ${a['ALL']['pnl']:+.2f}")
    row_pmf("truncated normal (before)", pmf_default)
    for sh in (0.0, 1.0, 1.5, 2.0):
        row_pmf(f"min-of-two, rest shift {sh}", pmf_sameday_low(shift=sh))
    late = [f for f in scored if f["target_date"] >= "2026-12-05"]
    row_pmf("held-out Dec 5-6: before", pmf_default, late)
    row_pmf("held-out Dec 5-6: offsets Dec2-4", pmf_sameday_low({0: 5 / 18, 1: 11 / 18, 2: 2 / 18}), late)

    if "--detail" in sys.argv:
        print("\nper-day mean error after correction (kind lead date: raw | current | hl3)")
        days = defaultdict(list)
        for f in scored:
            days[(f["kind"], f["lead"], f["target_date"])].append(f)
        for key in sorted(days):
            fs = days[key]
            m = lambda fn: sum(f["actual"] - f["mu_raw"] - fn(f) for f in fs) / len(fs)
            print(key, f"{m(lambda f: 0):+.2f} | {m(cur):+.2f} | {m(hb):+.2f}")


if __name__ == "__main__":
    main()
