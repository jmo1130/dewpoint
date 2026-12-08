"""Backtest: can a simple short-horizon model beat Kalshi's 15-minute BTC up/down price after fees?

Inputs (from tools/btc15_pull.py): data/btc15/raw/. Output: reports/btc15_backtest.md (+ printed summary).

Each KXBTC15M market asks: will the 60-second average of the CF Benchmarks BRTI in the last minute of the
window be >= the target (the same average taken in the minute before the window opened)?

Model ("fair value"): BTC as a random walk with realized volatility from the last hour of 1-minute
returns. With price S now, target K and m minutes left, the final one-minute average has variance
sigma^2 * (m - 2/3) (a one-minute average removes 2/3 of the last minute's variance), plus a small
term for the gap between our free exchange prices and the BRTI. P(yes) = Phi(ln(S/K) / sd).

The test is deliberately generous to the model: it reads BTC and the Kalshi quote at the same minute
close (zero latency). A second pass waits one minute before trading, which is closer to reality.
"""
import gzip
import json
import math
import os
import sys

import numpy as np
import pandas as pd

RAW = os.path.join(os.path.dirname(__file__), "..", "data", "btc15", "raw")
REPORT = os.path.join(os.path.dirname(__file__), "..", "reports", "btc15_backtest.md")
SERIES = "KXBTC15M"


def phi(x):
    return 0.5 * (1 + np.vectorize(math.erf)(np.asarray(x) / math.sqrt(2)))


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return np.nan


def ts(s):
    t = pd.Timestamp(s)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return int(t.value // 10**9)


def fee(p, rate=0.07):
    return rate * p * (1 - p)


def fee_rounded(p, n=1, rate=0.07):
    return np.ceil(rate * n * p * (1 - p) * 100 - 1e-9) / 100 / n


def load():
    with gzip.open(os.path.join(RAW, f"kalshi_{SERIES}_meta.json.gz"), "rt") as f:
        meta = json.load(f)
    rows = []
    for m in meta["markets"]:
        rows.append(dict(
            ticker=m["ticker"], open_ts=ts(m["open_time"]), close_ts=ts(m["close_time"]),
            strike=fnum(m.get("floor_strike")), exp_value=fnum(m.get("expiration_value")),
            result=m.get("result"), volume=fnum(m.get("volume_fp", m.get("volume"))),
            oi=fnum(m.get("open_interest_fp", m.get("open_interest"))), status=m.get("status")))
    mk = pd.DataFrame(rows)
    mk = mk[mk.result.isin(["yes", "no"])].copy()
    mk["y"] = (mk.result == "yes").astype(int)

    crow = []
    with gzip.open(os.path.join(RAW, f"kalshi_{SERIES}_candles.jsonl.gz"), "rt") as f:
        for line in f:
            d = json.loads(line)
            for c in d["candles"]:
                g = lambda k, s: fnum((c.get(k) or {}).get(s))
                crow.append(dict(ticker=d["ticker"], t=int(c["end_period_ts"]),
                                 bid=g("yes_bid", "close_dollars"), ask=g("yes_ask", "close_dollars"),
                                 last=g("price", "close_dollars"), vol=fnum(c.get("volume_fp", c.get("volume")))))
    cd = pd.DataFrame(crow)

    spot = {}
    for name in ("coinbase", "bitstamp"):
        p = os.path.join(RAW, f"btc_1m_{name}.csv.gz")
        if os.path.exists(p):
            s = pd.read_csv(p).drop_duplicates("t").set_index("t").sort_index()
            spot[name] = s
    return meta, mk, cd, spot


def composite(spot):
    # minute candles keyed by start time t; the close is the price at t+60
    frames = []
    for name, s in spot.items():
        frames.append(s[["open", "high", "low", "close"]].add_prefix(name + "_"))
    df = pd.concat(frames, axis=1).sort_index()
    for k in ("open", "high", "low", "close"):
        cols = [c for c in df.columns if c.endswith("_" + k)]
        df[k] = df[cols].mean(axis=1)
    df["avg"] = df[["open", "high", "low", "close"]].mean(axis=1)  # stand-in for the 60-second average
    full = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 60, 60)
    df = df.reindex(full)
    df["close"] = df["close"].ffill()
    df["ret"] = np.log(df["close"]).diff()
    # realized vol per minute: EWMA of squared 1-minute returns, ~60-minute half-life-ish
    df["var1"] = (df["ret"] ** 2).ewm(halflife=60, min_periods=30).mean()
    return df


def main():
    meta, mk, cd, spot = load()
    out = []
    P = lambda *a: out.append(" ".join(str(x) for x in a))

    series = (meta.get("series") or {}).get("series", {})
    P(f"# Kalshi 15-minute BTC (KXBTC15M) backtest\n")
    P(f"Data pulled {meta.get('pulled')}. {len(mk)} settled markets, "
      f"{pd.to_datetime(mk.close_ts.min(), unit='s'):%Y-%m-%d %H:%M} to {pd.to_datetime(mk.close_ts.max(), unit='s'):%Y-%m-%d %H:%M} UTC.")
    if series:
        P(f"Series: {series.get('title')}; settlement sources: {[s.get('name') for s in series.get('settlement_sources') or []]}; "
          f"fee type {series.get('fee_type')} x{series.get('fee_multiplier')}.\n")

    # ---------- volume and liquidity ----------
    mk["day"] = pd.to_datetime(mk.close_ts, unit="s").dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.date
    mk["hour_et"] = pd.to_datetime(mk.close_ts, unit="s").dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.hour
    v = mk.volume
    P("## Volume and liquidity\n")
    P(f"- Contracts per 15-minute market: median {v.median():,.0f}, p10 {v.quantile(.1):,.0f}, p90 {v.quantile(.9):,.0f}, max {v.max():,.0f}.")
    daily = mk.groupby("day").volume.sum()
    P(f"- Contracts per day: median {daily.median():,.0f} (range {daily.min():,.0f} to {daily.max():,.0f}); "
      f"total over the window {v.sum():,.0f}.")
    hr = mk.groupby("hour_et").volume.median()
    P(f"- Busiest hour (ET, median per market): {hr.idxmax()}:00 at {hr.max():,.0f}; quietest {hr.idxmin()}:00 at {hr.min():,.0f}.")
    P(f"- Share of markets settling Yes (up): {mk.y.mean():.1%}.")
    cd2 = cd.merge(mk[["ticker", "open_ts", "close_ts", "strike", "y"]], on="ticker")
    cd2["min_left"] = (cd2.close_ts - cd2.t) / 60
    q = cd2[(cd2.bid > 0) & (cd2.ask < 1) & (cd2.ask > cd2.bid)].copy()
    q["spread"] = q.ask - q.bid
    if len(q):
        P(f"- Quoted spread at minute closes: median {q.spread.median()*100:.1f}c, mean {q.spread.mean()*100:.2f}c; "
          f"one cent wide {(q.spread <= 0.0101).mean():.0%} of the time.")
    bp = os.path.join(RAW, f"kalshi_{SERIES}_orderbooks.json.gz")
    if os.path.exists(bp):
        with gzip.open(bp, "rt") as f:
            snaps = json.load(f)
        depths = []
        for s in snaps:
            ob = (s.get("book") or {}).get("orderbook_fp") or (s.get("book") or {}).get("orderbook") or {}
            yes = ob.get("yes_dollars") or ob.get("yes") or []
            no = ob.get("no_dollars") or ob.get("no") or []
            def top(levels, n=3):
                lv = sorted(([fnum(a), fnum(b)] for a, b in levels), key=lambda x: -x[0])[:n]
                if lv and lv[0][0] > 1:
                    lv = [[a / 100, b] for a, b in lv]
                return sum(b for a, b in lv)
            depths.append((top(yes, 1), top(no, 1), top(yes, 5), top(no, 5)))
        if depths:
            d = np.array(depths)
            P(f"- Order book ({len(snaps)} snapshots of the open market): median size at best yes bid {np.median(d[:,0]):,.0f}, "
              f"best no bid {np.median(d[:,1]):,.0f}; top 5 levels {np.median(d[:,2]):,.0f} / {np.median(d[:,3]):,.0f} contracts.")
    P("")

    # ---------- settlement proxy check ----------
    sp = composite(spot)
    mk["proxy_final"] = sp["avg"].reindex(mk.close_ts - 60).values
    mk["proxy_target"] = sp["avg"].reindex(mk.open_ts - 60).values
    ok = mk.dropna(subset=["proxy_final", "exp_value", "strike", "proxy_target"])
    err = ok.proxy_final - ok.exp_value
    terr = ok.proxy_target - ok.strike
    same = ((ok.proxy_final >= ok.proxy_target) == (ok.y == 1)).mean()
    basis_sd = float(np.nanstd(err))
    P("## How well free exchange prices track the settlement index\n")
    P(f"- Coinbase+Bitstamp 1-minute average vs Kalshi's published final value: mean error ${err.mean():,.2f}, sd ${basis_sd:,.2f}, "
      f"median abs ${err.abs().median():,.2f} (n={len(ok)}). Target check: sd ${terr.std():,.2f}.")
    P(f"- The proxy alone gets the up/down result right {same:.1%} of the time (misses are windows that finished within a few dollars).")
    gap = (ok.exp_value - ok.strike).abs()
    P(f"- Final move from target: median ${gap.median():,.0f}; {(gap < 25).mean():.1%} of windows finished within $25.\n")

    # ---------- model vs market at checkpoints ----------
    q = cd2[(cd2.bid >= 0) & (cd2.ask <= 1) & cd2.bid.notna() & cd2.ask.notna() & (cd2.ask > 0)].copy()
    q = q[(q.t > q.open_ts) & (q.t < q.close_ts)]
    q["mid"] = (q.bid + q.ask) / 2
    # BTC price at minute close t is the close of the candle starting at t-60
    q["S"] = sp["close"].reindex(q.t - 60).values
    q["var1"] = sp["var1"].reindex(q.t - 60).values
    q = q.dropna(subset=["S", "var1", "strike"])
    q = q[q.min_left >= 1]
    m_left = q.min_left.values
    sd = np.sqrt(q.var1.values * np.maximum(m_left - 2 / 3, 0.34) + (basis_sd / q.S.values) ** 2)
    q["model"] = np.clip(phi(np.log(q.S.values / q.strike.values) / sd), 0.001, 0.999)
    q["k"] = (15 - q.min_left).round().astype(int)

    P("## Forecast accuracy: model vs market mid (Brier, lower is better)\n")
    P("| Minutes into window | Markets | Market mid | Model | Model better? |")
    P("|---|---|---|---|---|")
    for k in (1, 3, 5, 8, 10, 12, 13, 14):
        s = q[q.k == k]
        if len(s) < 50:
            continue
        bm = ((s.mid - s.y) ** 2).mean()
        bmod = ((s.model - s.y) ** 2).mean()
        dd = (s.model - s.y) ** 2 - (s.mid - s.y) ** 2
        tstat = dd.mean() / (dd.std() / math.sqrt(len(dd)))
        P(f"| {k} | {len(s)} | {bm:.4f} | {bmod:.4f} | {'yes' if bmod < bm else 'no'} (t={-tstat:+.1f}) |")
    P("")

    # Does the model add anything the market doesn't already know? Out-of-sample logistic blend.
    def logit(p):
        p = np.clip(p, 0.005, 0.995)
        return np.log(p / (1 - p))
    q = q.sort_values("t")
    cut = q.t.quantile(0.6)
    tr, te = q[q.t <= cut], q[q.t > cut]
    try:
        from numpy.linalg import lstsq
        def fit(X, y, iters=50):
            w = np.zeros(X.shape[1])
            for _ in range(iters):
                p = 1 / (1 + np.exp(-X @ w))
                W = p * (1 - p) + 1e-9
                H = X.T @ (X * W[:, None]) + 1e-6 * np.eye(X.shape[1])
                w += np.linalg.solve(H, X.T @ (y - p))
            return w
        X = lambda d: np.c_[np.ones(len(d)), logit(d.mid.values), logit(d.model.values)]
        w = fit(X(tr), tr.y.values)
        pb = 1 / (1 + np.exp(-X(te) @ w))
        bb = ((pb - te.y) ** 2).mean()
        bm = ((te.mid - te.y) ** 2).mean()
        P(f"Blend test (fit on first 60% of time, scored on last 40%): weight on market {w[1]:.2f}, on model {w[2]:.2f}; "
          f"Brier market {bm:.4f} vs blend {bb:.4f} ({'blend better' if bb < bm else 'no improvement'}).\n")
    except Exception as e:
        P(f"Blend test failed: {e}\n")

    # ---------- trading simulation ----------
    P("## Trading simulation (buy at the ask when model edge exceeds fee + threshold; 1 contract)\n")
    P("Taker fee 0.07 x p x (1-p), rounded up to the cent for a 1-contract order and unrounded for large orders. "
      "Each market can trade once per checkpoint (minutes 2, 5, 8, 11, 13).\n")
    P("| Latency | Threshold | Trades | Win % | Avg P&L / contract (rounded fee) | Avg P&L (unrounded fee) | t-stat |")
    P("|---|---|---|---|---|---|---|")
    qi = q.set_index(["ticker", "t"])
    for lat in (0, 1):
        base = q[q.k.isin([2, 5, 8, 11, 13])].copy()
        if lat:
            nxt = qi.reindex(list(zip(base.ticker, base.t + 60)))
            base["bid"] = nxt.bid.values
            base["ask"] = nxt.ask.values
            base = base.dropna(subset=["bid", "ask"])
        for thr in (0.0, 0.02, 0.05, 0.10):
            yes_edge = base.model - base.ask - fee(base.ask)
            no_price = 1 - base.bid
            no_edge = (1 - base.model) - no_price - fee(no_price)
            by = (yes_edge > thr) & (base.ask > 0.01) & (base.ask < 0.99)
            bn = (no_edge > thr) & (base.bid > 0.01) & (base.bid < 0.99) & ~by
            pnl_r = np.r_[(base.y[by] - base.ask[by] - fee_rounded(base.ask[by])).values,
                          ((1 - base.y[bn]) - no_price[bn] - fee_rounded(no_price[bn])).values]
            pnl_u = np.r_[(base.y[by] - base.ask[by] - fee(base.ask[by])).values,
                          ((1 - base.y[bn]) - no_price[bn] - fee(no_price[bn])).values]
            win = np.r_[base.y[by].values, 1 - base.y[bn].values]
            n = len(pnl_r)
            if n < 10:
                P(f"| {lat} min | {thr*100:.0f}c | {n} | | | | |")
                continue
            t = pnl_u.mean() / (pnl_u.std() / math.sqrt(n))
            P(f"| {lat} min | {thr*100:.0f}c | {n} | {win.mean():.0%} | {pnl_r.mean()*100:+.2f}c | {pnl_u.mean()*100:+.2f}c | {t:+.1f} |")
    P("")

    # ---------- the "first reading" call (what Purple Salmon scores) ----------
    P("## Calling direction at the open\n")
    first = q[q.k == 1].copy()
    mk_s = mk.set_index("ticker")
    prev = mk.sort_values("close_ts")
    prev["prev_up"] = prev.y.shift(1)
    first = first.merge(prev[["ticker", "prev_up"]], on="ticker")
    first["ret60"] = np.log(sp["close"].reindex(first.open_ts - 60).values / sp["close"].reindex(first.open_ts - 3660).values)
    first = first.dropna(subset=["ret60", "prev_up"])
    P(f"- Market mid one minute in: Brier {((first.mid - first.y)**2).mean():.4f}; a flat 50% scores 0.2500.")
    P(f"- After an up window the next window went up {first[first.prev_up==1].y.mean():.1%} (n={int((first.prev_up==1).sum())}); "
      f"after a down window {first[first.prev_up==0].y.mean():.1%}.")
    first["mom"] = np.sign(first.ret60)
    P(f"- Following the last hour's direction calls it right {((first.mom > 0) == (first.y == 1)).mean():.1%} of the time; "
      f"the market's favourite one minute in is right {((first.mid > 0.5) == (first.y == 1))[first.mid != 0.5].mean():.1%}.")
    P("")

    text = "\n".join(out)
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w") as f:
        f.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
