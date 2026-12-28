"""State daily markets: a simple momentum model vs the market at several hours of the prior day."""
import gzip
import json

import numpy as np
import pandas as pd
from scipy import stats

from load import RAW, kalshi_markets

FEE = 0.07


def state_candles():
    with gzip.open(RAW + "/kalshi_gas_candles_states.json.gz", "rt") as f:
        c = json.load(f)
    rows = []
    for t, cs in c.items():
        for x in cs:
            g = lambda d: float(d["close_dollars"]) if d and d.get("close_dollars") not in (None, "") else None
            rows.append((t, pd.Timestamp(x["end_period_ts"], unit="s", tz="UTC"), g(x.get("yes_bid")), g(x.get("yes_ask")),
                         float(x.get("volume_fp") or 0)))
    return pd.DataFrame(rows, columns=["ticker", "ts", "bid", "ask", "vol"]).sort_values("ts")


def run(st, hours=(9, 10, 12, 16), edge=0.05, min_hist=21):
    mk = kalshi_markets(st)
    mk = mk[mk["result"].isin(["yes", "no"]) & (mk["strike_type"] == "greater")]
    A = mk.groupby("date")["value"].first().asfreq("D")
    dA = A.diff() * 100
    C = state_candles()
    G = dict(tuple(C.dropna(subset=["bid", "ask"]).groupby("ticker")))
    rows = []
    for d, ms in mk.groupby("date"):
        hist = dA[:d - pd.Timedelta("1D")].dropna()
        if len(hist) < min_hist or pd.isna(A.get(d - pd.Timedelta("1D"))):
            continue
        x, y = hist.shift(1).values[1:], hist.values[1:]
        ok = ~np.isnan(x)
        phi = np.clip(np.dot(x[ok], y[ok]) / max(np.dot(x[ok], x[ok]), 1e-9), 0, 1)  # walk-forward AR(1)
        res = y[ok] - phi * x[ok]
        sd = max(np.sqrt(np.mean(res[-28:] ** 2)) * 1.15, 0.3)
        mu = phi * hist.iloc[-1]
        A0 = A[d - pd.Timedelta("1D")]
        for h in hours:
            snap = (d - pd.Timedelta("1D") + pd.Timedelta(hours=h)).tz_localize("America/New_York").tz_convert("UTC")
            for _, m in ms.iterrows():
                q = G.get(m["ticker"])
                if q is None:
                    continue
                q = q[(q["ts"] <= snap) & (q["ts"] > snap - pd.Timedelta(hours=8))]
                if q.empty:
                    continue
                q = q.iloc[-1]
                z = ((m["strike"] - A0) * 100 - mu) / sd
                p = float(stats.t.sf(z / np.sqrt(3 / 5), 5))
                rows.append(dict(state=st[-2:], date=d, hour=h, strike=m["strike"], y=float(m["result"] == "yes"),
                                 bid=q["bid"], ask=q["ask"], p_model=np.clip(p, .005, .995)))
    s = pd.DataFrame(rows)
    s["mid"] = (s["bid"] + s["ask"]) / 2
    fee = lambda v: np.ceil(FEE * v * (1 - v) * 100) / 100
    by = (s["p_model"] - s["ask"] - fee(s["ask"]) > edge) & (s["ask"] > 0)
    na = 1 - s["bid"]
    bn = ((1 - s["p_model"]) - na - fee(na) > edge) & (s["bid"] > 0)
    s["trade"] = by | bn
    s["cost"] = np.where(by, s["ask"] + fee(s["ask"]), 0) + np.where(bn, na + fee(na), 0)
    s["pnl"] = np.where(by, s["y"] - s["ask"] - fee(s["ask"]), 0) + np.where(bn, (1 - s["y"]) - na - fee(na), 0)
    return s


def summary(s):
    out = []
    for (st, h), g in s.groupby(["state", "hour"]):
        live = g[(g["ask"] > 0) & (g["bid"] < 1)]
        bm = ((live["p_model"] - live["y"]) ** 2).groupby(live["date"]).sum().mean()
        bk = ((live["mid"] - live["y"]) ** 2).groupby(live["date"]).sum().mean()
        t = g[g["trade"]]
        dp = t.groupby("date")["pnl"].sum()
        out.append(dict(state=st, hour_et=h, days=g["date"].nunique(), brier_model=round(bm, 3), brier_mkt=round(bk, 3),
                        trades=len(t), roi=round(t["pnl"].sum() / t["cost"].sum(), 3) if len(t) else None,
                        pnl_per_contract=round(t["pnl"].mean(), 3) if len(t) else None,
                        days_up=f"{(dp > 0).sum()}/{len(dp)}"))
    return pd.DataFrame(out)


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    allr = pd.concat([run(st) for st in ["KXAAAGASDCA", "KXAAAGASDFL", "KXAAAGASDTX", "KXAAAGASDNY"]])
    print(summary(allr).to_string(index=False))
    for h, g in allr.groupby("hour"):
        t = g[g["trade"]]
        print(h, "all states: trades", len(t), "ROI", round(t["pnl"].sum() / t["cost"].sum(), 3), "pnl/contract", round(t["pnl"].mean(), 3))
