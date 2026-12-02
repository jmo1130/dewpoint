"""Backtest of the grid desk model against Kalshi KXTXERCOTPEAKD (research; needs pandas + numpy).

Inputs (all in the repo):
  data/grid/ercot_hourly.csv                    ERCOT hourly system load: day-ahead forecast (the
                                                 vintage published 09:30 Central the day before) and actual
  data/grid/raw/kalshi_KXTXERCOTPEAKD_*.gz      every market and its hourly candles (tools/grid_pull.py)

Walk-forward: every input a forecast uses was known before the market priced the day.
Writes reports/grid_backtest.md.
"""
import gzip
import json
import math
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "grid", "raw")
MON = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
SIGMA_SCALE, WINDOW = 1.25, 365


def norm_sf(z):
    return 0.5 * np.vectorize(math.erfc)(np.asarray(z) / math.sqrt(2))


def fee(p):
    return np.ceil(0.07 * p * (1 - p) * 100 - 1e-9) / 100


def load_ercot():
    h = pd.read_csv(os.path.join(ROOT, "data", "grid", "ercot_hourly.csv"), parse_dates=["op_day"])
    F = h.pivot_table(index="op_day", columns="he", values="fc_da").reindex(columns=range(1, 25))
    A = h.pivot_table(index="op_day", columns="he", values="actual").reindex(columns=range(1, 25))
    idx = pd.date_range(F.index.min(), F.index.max(), freq="D")
    return F.reindex(idx), A.reindex(idx)


def load_kalshi():
    meta = json.load(gzip.open(os.path.join(RAW, "kalshi_KXTXERCOTPEAKD_meta.json.gz")))
    rows = []
    for m in meta["markets"]:
        e = m["event_ticker"].split("-")[1]
        ev_day = pd.Timestamp(2000 + int(e[:2]), MON[e[2:5]], int(e[5:]))
        v = m.get("expiration_value")
        rows.append(dict(ticker=m["ticker"], op_day=ev_day - pd.Timedelta(days=1), strike=float(m["floor_strike"]),
                         result=m.get("result"), exp_value=float(v.replace(",", "").replace(" MW", "")) if v else None,
                         volume=float(m.get("volume_fp") or 0)))
    mk = pd.DataFrame(rows)
    c = []
    for line in gzip.open(os.path.join(RAW, "kalshi_KXTXERCOTPEAKD_candles.jsonl.gz"), "rt"):
        line = json.loads(line)
        for k in line["candles"]:
            g = lambda side: float(k[side]["close_dollars"]) if (k.get(side) or {}).get("close_dollars") not in (None, "") else np.nan
            c.append((line["ticker"], k["end_period_ts"], g("yes_bid"), g("yes_ask"), float(k.get("volume_fp") or 0)))
    cd = pd.DataFrame(c, columns=["ticker", "ts", "bid", "ask", "vol"]).merge(mk, on="ticker")
    cd["t"] = pd.to_datetime(cd.ts, unit="s", utc=True).dt.tz_convert("America/Chicago").dt.tz_localize(None)
    return mk, cd


def market_at(cd, hour):
    cut = cd.op_day + pd.Timedelta(hours=hour)
    q = cd[cd.t <= cut].sort_values("t").groupby("ticker").last().reset_index()
    q = q[q.exp_value.notna()].copy()
    q["y"] = (q.result == "yes").astype(float)
    ok = q.bid.notna() & q.ask.notna() & (q.ask > q.bid)
    q["mid"] = np.where(ok, (q.bid + q.ask) / 2, np.nan)
    return q


def day_ahead(F, A):
    """mu = ERCOT's day-ahead peak; sigma = trailing-year mean |error| share x 1.25 (known through D-2)."""
    fc, act = F.max(axis=1, skipna=False), A.max(axis=1, skipna=False)
    rel = ((act - fc).abs() / fc).shift(2)
    pct = rel.rolling(WINDOW, min_periods=60).mean() * SIGMA_SCALE
    return pd.DataFrame(dict(mu=fc, s=np.maximum(pct, 0.012) * fc, obs_max=-np.inf, act=act))


def nowcast(F, A, h, decay=0.85, k=3):
    """At h:00 Central on the operating day, with actuals through HE h-1: scale the rest of ERCOT's
    day-ahead curve by the last k hours' ratio of actual to forecast (fading out), and floor the peak
    at what has already printed. Sigma from the trailing year of the same hour's errors."""
    known = max(h - 1, 0)
    obs_max = A.loc[:, 1:known].max(axis=1) if known else pd.Series(-np.inf, index=F.index)
    r = (A[list(range(max(1, known - k + 1), known + 1))] / F[list(range(max(1, known - k + 1), known + 1))] - 1).mean(axis=1) if known else pd.Series(0.0, index=F.index)
    rem = list(range(known + 1, 25))
    adj = np.outer(r.fillna(0), decay ** (np.array(rem) - known))
    pred = pd.Series((F[rem].values * (1 + adj)).max(axis=1), index=F.index)
    rel = (A[rem].max(axis=1) / pred - 1).shift(2)
    s = np.sqrt((rel ** 2).rolling(120, min_periods=40).mean()) * pred
    return pd.DataFrame(dict(mu=pred, s=s, obs_max=obs_max, act=A.max(axis=1)))


def evaluate(model, q, edge=0.10):
    q = q.join(model[["mu", "s", "obs_max"]], on="op_day").dropna(subset=["mu", "s"])
    q["p"] = np.where(q.obs_max > q.strike, 1.0, norm_sf((q.strike - q.mu) / q.s))
    m = q[q.mid.notna()]
    tr = []
    for r in q.itertuples():
        if 0 < r.ask < 1 and r.p - r.ask - fee(r.ask) > edge:
            tr.append((r.op_day, r.y - r.ask - fee(r.ask)))
        if 0 < r.bid < 1 and r.bid - r.p - fee(r.bid) > edge:
            tr.append((r.op_day, (1 - r.y) - (1 - r.bid) - fee(r.bid)))
    t = pd.DataFrame(tr, columns=["d", "pnl"])
    return dict(days=m.op_day.nunique(), n=len(m), bm=((m.p - m.y) ** 2).mean(), bk=((m.mid - m.y) ** 2).mean(),
                trades=len(t), avg=t.pnl.mean() * 100 if len(t) else float("nan"), tot=t.pnl.sum() if len(t) else 0.0,
                tstat=(t.pnl.mean() / t.pnl.std() * math.sqrt(len(t))) if len(t) > 2 else float("nan"))


def main():
    F, A = load_ercot()
    mk, cd = load_kalshi()
    fc, act = F.max(axis=1), A.max(axis=1)
    err = (act - fc).dropna()
    lines = ["# Grid desk backtest: ERCOT daily peak vs Kalshi KXTXERCOTPEAKD", "",
             "Research only. Not for public pages.", "",
             "## ERCOT's own day-ahead peak forecast (published 09:30 Central the day before)", "",
             f"{len(err)} operating days, {err.index.min().date()} to {err.index.max().date()}: mean error (actual minus forecast) "
             f"{err.mean():+,.0f} MW, mean absolute error {err.abs().mean():,.0f} MW ({(err.abs() / fc[err.index]).mean() * 100:.1f}%), "
             f"standard deviation {err.std():,.0f} MW.", ""]
    ev = mk.groupby("op_day").exp_value.first().dropna()
    j = pd.concat([ev, act], axis=1, join="inner")
    lines += [f"Kalshi's settled value equals the ERCOT actual peak in this file on {(abs(j.iloc[:, 0] - j.iloc[:, 1]) < 1).sum()} of {len(j)} days.", "",
              "## Model vs market", "",
              f"Market history: {mk.op_day.min().date()} to {ev.index.max().date()}, {mk.op_day.nunique()} operating days, "
              f"{mk.volume.sum():,.0f} contracts. The market opens at midnight Central on the operating day.", "",
              "Brier is per strike against the bid/ask mid at that hour; paper trades take the ask (or hit the bid) when the model "
              "is more than 10 cents away after Kalshi's fee, one contract each.", "",
              "| Model | Market hour (Central) | Days | Strikes | Model Brier | Market Brier | Trades | Avg P&L (cents) | Total ($/1-lot) | t |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    da = day_ahead(F, A)
    for h in (1, 2, 4, 6, 9, 12, 15):
        q = market_at(cd, h)
        for name, mdl in (("Day-ahead (ERCOT forecast + spread)", da), ("Intraday nowcast", nowcast(F, A, h))):
            if name.startswith("Intraday") and h < 4:
                continue
            r = evaluate(mdl, q)
            lines.append(f"| {name} | {h}:00 | {r['days']} | {r['n']} | {r['bm']:.4f} | {r['bk']:.4f} | {r['trades']} | "
                         f"{r['avg']:+.1f} | {r['tot']:+.2f} | {r['tstat']:+.1f} |")
    text = "\n".join(lines) + "\n"
    print(text)
    out = os.path.join(ROOT, "reports", "grid_backtest.md")
    with open(out, "w") as f:
        f.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
