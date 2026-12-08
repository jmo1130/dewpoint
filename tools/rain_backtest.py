"""Backtest: can archived day-ahead model precipitation beat the Kalshi daily rain
(KXRAIN) price? Reads data/rain/raw from tools/rain_pull.py, writes reports/rain_backtest.md.

Snapshot A = 16:00 UTC on D-1 (11 AM ET, the Dewpoint run time).
Forecasts: Open-Meteo previous-runs. *_previous_day2 = forecasts made >=24h before the
hour, entirely issued before snapshot A for the whole CLI day (conservative / stale).
*_previous_day1 = made ~24h before each hour, so the evening hours of D use runs a bit
after snapshot A (mildly optimistic). Reporting both brackets the honest answer."""
import datetime as dt
import gzip
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from rain_pull import CITIES, MODELS

RAW = os.path.join(os.path.dirname(__file__), "..", "data", "rain", "raw")
REPORT = os.path.join(os.path.dirname(__file__), "..", "reports", "rain_backtest.md")
MON = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}


def fee(p):
    return 0.07 * p * (1 - p)


def ev_date(ev):
    s = ev.split("-")[1]
    return dt.date(2000 + int(s[:2]), MON[s[2:5]], int(s[5:]))


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def dollars(c, side):
    v = (c.get(side) or {}).get("close_dollars")
    if v is None:
        v = (c.get(side) or {}).get("close")  # historical endpoint: dollar strings
    return None if v is None else float(v)


def load():
    meta = {m["ticker"]: m for m in json.load(gzip.open(os.path.join(RAW, "kalshi_meta.json.gz"), "rt"))}
    candles = {}
    for line in gzip.open(os.path.join(RAW, "kalshi_candles.jsonl.gz"), "rt"):
        r = json.loads(line)
        candles[r["ticker"]] = r["candles"]
    fc = json.load(gzip.open(os.path.join(RAW, "openmeteo_prev_runs.json.gz"), "rt"))
    return meta, candles, fc


def daily_sums(h, off):
    """{date: {key: sum over the LST day}} for every forecast column."""
    times = [dt.datetime.fromisoformat(t) for t in h.get("time", [])]
    out = {}
    for k, vals in h.items():
        if k == "time":
            continue
        for t, v in zip(times, vals):
            d = (t - dt.timedelta(hours=off)).date()
            dd = out.setdefault(d, {}).setdefault(k, [0.0, 0])
            if v is not None:
                dd[0] += v
                dd[1] += 1
    return {d: {k: (s if n >= 22 else None) for k, (s, n) in kv.items()} for d, kv in out.items()}


def snapshot(cs, t_snap, close_ts):
    if close_ts is not None and close_ts <= t_snap:
        return None
    best = None
    for c in cs:
        if c["end_period_ts"] <= t_snap:
            best = c
    if not best or t_snap - best["end_period_ts"] > 3 * 3600:
        return None
    b, a = dollars(best, "yes_bid"), dollars(best, "yes_ask")
    if b is None or a is None or a <= 0 or a < b:
        return None
    return b, a


def logistic_fit(X, y, l2=1e-3, iters=200):
    w = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (p - y) / len(y) + l2 * w
        H = (X.T * (p * (1 - p))) @ X / len(y) + l2 * np.eye(len(w))
        w -= np.linalg.solve(H, g)
    return w


def feats(row, lag, thr=0.01):
    vals = [row.get(f"precipitation_previous_day{lag}_{m}") for m in MODELS]
    vals = [v for v in vals if v is not None]
    if len(vals) < 3:
        return None
    frac = sum(v >= thr for v in vals) / len(vals)
    med = float(np.median(vals))
    return [1.0, frac, math.log1p(20 * med), math.log1p(20 * max(vals))]


def main():
    meta, candles, fc = load()
    sums = {c: daily_sums(fc.get(c, {}), CITIES[c][3]) for c in CITIES}
    rows = []
    for t, m in meta.items():
        if t not in candles or m.get("result") not in ("yes", "no"):
            continue
        city = t.split("-")[2]
        if city not in CITIES:
            continue
        d = ev_date(m["event_ticker"])
        y = 1 if m["result"] == "yes" else 0
        snapA = dt.datetime(d.year, d.month, d.day, 16, tzinfo=dt.timezone.utc).timestamp() - 86400
        close_ts = ts(m["close_time"]) if m.get("close_time") else None
        q = snapshot(candles[t], snapA, close_ts)
        fr = sums.get(city, {}).get(d, {})
        rows.append(dict(t=t, city=city, d=d, y=y, q=q, vol=float(m.get("volume_fp") or 0),
                         f1=feats(fr, 1), f2=feats(fr, 2),
                         an=[fr.get(f"precipitation_{mm}") for mm in MODELS]))
    L = []
    L.append("# Rain desk backtest: Kalshi daily rain (KXRAIN)\n")
    days = sorted({r["d"] for r in rows})
    L.append(f"Settled markets with candles: {len(rows)} across {len({r['city'] for r in rows})} cities, "
             f"{days[0]} to {days[-1]}. Base rate of Yes: {np.mean([r['y'] for r in rows]):.3f}.\n")

    for lag in (2, 1):
        R = [r for r in rows if r["q"] and r[f"f{lag}"]]
        if len(R) < 50:
            L.append(f"\nLag {lag}: only {len(R)} usable rows\n")
            continue
        X = np.array([r[f"f{lag}"] for r in R])
        y = np.array([r["y"] for r in R], float)
        mid = np.array([(r["q"][0] + r["q"][1]) / 2 for r in R])
        bid = np.array([r["q"][0] for r in R])
        ask = np.array([r["q"][1] for r in R])
        # leave-one-week-out CV
        wk = np.array([(r["d"] - days[0]).days // 7 for r in R])
        p = np.zeros(len(R))
        for k in np.unique(wk):
            tr = wk != k
            w = logistic_fit(X[tr], y[tr])
            p[~tr] = 1 / (1 + np.exp(-X[~tr] @ w))
        # blend: logit(mid) + model logit, CV too
        lm = np.log(np.clip(mid, .01, .99) / (1 - np.clip(mid, .01, .99)))
        Xb = np.column_stack([X, lm])
        pb = np.zeros(len(R))
        for k in np.unique(wk):
            tr = wk != k
            w = logistic_fit(Xb[tr], y[tr])
            pb[~tr] = 1 / (1 + np.exp(-Xb[~tr] @ w))
        wfull = logistic_fit(Xb, y)
        br = lambda q: float(np.mean((q - y) ** 2))
        L.append(f"\n## Forecast lag: previous_day{lag} ({'stale, all issued before 11 AM ET D-1' if lag == 2 else 'mildly optimistic'})\n")
        L.append(f"Rows {len(R)}. Median spread {np.median(ask - bid) * 100:.0f}c.\n")
        L.append("| Forecast | Brier |\n|---|---|")
        L.append(f"| Climatology (base rate) | {br(np.full(len(y), y.mean())):.4f} |")
        L.append(f"| Market mid, 11 AM ET D-1 | {br(mid):.4f} |")
        L.append(f"| Model (CV logistic on multi-model QPF) | {br(p):.4f} |")
        L.append(f"| Market + model blend (CV) | {br(pb):.4f} |")
        L.append(f"\nBlend weights (full fit) [const, frac wet, log med, log max, logit mid]: {np.round(wfull, 2).tolist()}\n")
        # trading: take ask if p - ask - fee > edge; sell (buy No) if bid - p - fee > edge
        L.append("| Rule | Trades | Win rate | Avg P&L per contract (after taker fee) | t |\n|---|---|---|---|---|")
        for name, pp in (("model", p), ("blend", pb)):
            for edge in (0.03, 0.06, 0.10):
                pnl = []
                for i in range(len(R)):
                    if pp[i] - ask[i] - fee(ask[i]) > edge:
                        pnl.append(y[i] - ask[i] - fee(ask[i]))
                    elif bid[i] - pp[i] - fee(bid[i]) > edge:
                        pnl.append(bid[i] - y[i] - fee(bid[i]))
                pnl = np.array(pnl)
                if len(pnl) > 1:
                    tstat = pnl.mean() / (pnl.std(ddof=1) / math.sqrt(len(pnl)))
                    L.append(f"| {name}, edge>{edge:.2f} | {len(pnl)} | {np.mean(pnl > 0):.2f} | {pnl.mean() * 100:+.2f}c | {tstat:.1f} |")
        # per-city brier difference
        L.append("\nBy city (model minus market Brier; negative = model better):\n")
        L.append("| City | n | Market | Model | Blend |\n|---|---|---|---|---|")
        cities = sorted({r["city"] for r in R})
        for c in cities:
            ix = np.array([r["city"] == c for r in R])
            L.append(f"| {c} | {ix.sum()} | {np.mean((mid[ix] - y[ix]) ** 2):.3f} | {np.mean((p[ix] - y[ix]) ** 2):.3f} | {np.mean((pb[ix] - y[ix]) ** 2):.3f} |")
        # calibration of market
        L.append("\nMarket calibration (mid bucket -> realized Yes rate, n):\n")
        for lo in np.arange(0, 1, 0.1):
            ix = (mid >= lo) & (mid < lo + 0.1)
            if ix.sum():
                L.append(f"- {lo:.1f}-{lo + .1:.1f}: {y[ix].mean():.2f} (n={ix.sum()}), model avg {p[ix].mean():.2f}")

    # ---- clean test: exact model runs, no look-ahead ----
    from rain_runs_pull import MODELS as RM
    for hour, snap_h, label in ((6, 16, "06Z D-1 run vs market at 11 AM ET D-1"),
                                (12, 20, "12Z D-1 run vs market at 3 PM ET D-1")):
        path = os.path.join(RAW, f"runs_{hour:02d}Z.json.gz")
        if not os.path.exists(path):
            continue
        runs = json.load(gzip.open(path, "rt"))
        R = []
        for r in rows:
            d = r["d"]
            run = f"{(d - dt.timedelta(days=1)).isoformat()}T{hour:02d}:00"
            h = runs.get(run, {}).get(r["city"])
            if not h or "time" not in h:
                continue
            off = CITIES[r["city"]][3]
            times = [dt.datetime.fromisoformat(t) for t in h["time"]]
            vals = []
            for mdl in RM:
                col = h.get(f"precipitation_{mdl}") or []
                tot, n = 0.0, 0
                for t, v in zip(times, col):
                    if (t - dt.timedelta(hours=1 + off)).date() == d:
                        if v is not None:
                            tot += v
                            n += 1
                if n >= 22:
                    vals.append(tot)
            if len(vals) < 3:
                continue
            t_snap = dt.datetime(d.year, d.month, d.day, snap_h, tzinfo=dt.timezone.utc).timestamp() - 86400
            m = meta[r["t"]]
            q = snapshot(candles[r["t"]], t_snap, ts(m["close_time"]) if m.get("close_time") else None)
            if not q:
                continue
            f = [1.0, sum(v >= 0.01 for v in vals) / len(vals), math.log1p(20 * float(np.median(vals))),
                 math.log1p(20 * max(vals))]
            R.append(dict(r, f=f, q=q))
        if len(R) < 50:
            L.append(f"\n## {label}: only {len(R)} rows\n")
            continue
        X = np.array([r["f"] for r in R]); y = np.array([r["y"] for r in R], float)
        bid = np.array([r["q"][0] for r in R]); ask = np.array([r["q"][1] for r in R]); mid = (bid + ask) / 2
        wk = np.array([(r["d"] - days[0]).days // 7 for r in R])
        lm = np.log(np.clip(mid, .01, .99) / (1 - np.clip(mid, .01, .99)))
        Xb = np.column_stack([X, lm])
        p = np.zeros(len(R)); pb = np.zeros(len(R))
        for k in np.unique(wk):
            tr = wk != k
            p[~tr] = 1 / (1 + np.exp(-X[~tr] @ logistic_fit(X[tr], y[tr])))
            pb[~tr] = 1 / (1 + np.exp(-Xb[~tr] @ logistic_fit(Xb[tr], y[tr])))
        br = lambda q: float(np.mean((q - y) ** 2))
        dd = sorted({r["d"] for r in R})
        L.append(f"\n## Clean test: {label}\n")
        L.append(f"Rows {len(R)}, days {dd[0]} to {dd[-1]}. Median spread {np.median(ask - bid) * 100:.0f}c.\n")
        L.append("| Forecast | Brier |\n|---|---|")
        L.append(f"| Market mid | {br(mid):.4f} |\n| Model (CV) | {br(p):.4f} |\n| Blend (CV) | {br(pb):.4f} |")
        L.append(f"\nBlend weights (full fit) [const, frac wet, log med, log max, logit mid]: {np.round(logistic_fit(Xb, y), 2).tolist()}\n")
        L.append("| Rule | Trades | Win rate | Avg P&L per contract (after taker fee) | t |\n|---|---|---|---|---|")
        for name, pp in (("model", p), ("blend", pb)):
            for edge in (0.03, 0.06, 0.10):
                pnl = []
                for i in range(len(R)):
                    if pp[i] - ask[i] - fee(ask[i]) > edge:
                        pnl.append(y[i] - ask[i] - fee(ask[i]))
                    elif bid[i] - pp[i] - fee(bid[i]) > edge:
                        pnl.append(bid[i] - y[i] - fee(bid[i]))
                pnl = np.array(pnl)
                if len(pnl) > 1:
                    tstat = pnl.mean() / (pnl.std(ddof=1) / math.sqrt(len(pnl)))
                    L.append(f"| {name}, edge>{edge:.2f} | {len(pnl)} | {np.mean(pnl > 0):.2f} | {pnl.mean() * 100:+.2f}c | {tstat:.1f} |")
        half = len(dd) // 2
        for nm, sel in (("first half", [r["d"] < dd[half] for r in R]), ("second half", [r["d"] >= dd[half] for r in R])):
            ix = np.array(sel)
            L.append(f"\n{nm}: market {np.mean((mid[ix]-y[ix])**2):.4f}, model {np.mean((p[ix]-y[ix])**2):.4f}, blend {np.mean((pb[ix]-y[ix])**2):.4f} (n={ix.sum()})")
    # sanity: same-day analysis precip vs outcome
    A = [(r["y"], np.nanmedian([v for v in r["an"] if v is not None])) for r in rows if any(v is not None for v in r["an"])]
    if A:
        hit = np.mean([(a >= 0.01) == bool(yv) for yv, a in A])
        L.append(f"\nSanity: model-analysis precip >= 0.01 in agrees with settlement on {hit:.2f} of {len(A)} market-days (station/day mapping check).\n")
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    open(REPORT, "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
