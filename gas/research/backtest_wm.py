"""Weekly (KXAAAGASW) and monthly (KXAAAGASM) national markets: model vs market."""
import gzip
import json
import os

import numpy as np
import pandas as pd
from scipy import stats

from load import RAW, aaa_daily, kalshi_markets
from horizon import HorizonModel, training_set, spot_daily, feats as _feats, add_gap

feats = lambda A, W, t: add_gap(_feats(A, W, t), t)

FEE = 0.07
DF_T = 5


def candles_wm():
    with gzip.open(os.path.join(RAW, "kalshi_gas_candles_wm.json.gz"), "rt") as f:
        c = json.load(f)
    rows = []
    for t, cs in c.items():
        for x in cs:
            g = lambda d: float(d["close_dollars"]) if d and d.get("close_dollars") not in (None, "") else None
            rows.append((t, pd.Timestamp(x["end_period_ts"], unit="s", tz="UTC"), g(x.get("yes_bid")), g(x.get("yes_ask"))))
    return pd.DataFrame(rows, columns=["ticker", "ts", "bid", "ask"]).dropna().sort_values("ts")


def p_above(A0, mu, sd, k):
    z = ((k - A0) * 100 - mu) / sd
    return float(stats.t.sf(z / np.sqrt((DF_T - 2) / DF_T), DF_T))


def vol_factor(A, W, m, t, lookback=56):
    """Recent realised 7-day forecast error vs the model's long-run sd, from AAA daily."""
    errs = []
    for k in range(7, lookback + 7):
        t0 = t - pd.Timedelta(days=k)
        t1 = t0 + pd.Timedelta(days=7)
        if t1 > t or t0 not in A.index or t1 not in A.index or pd.isna(A[t0]) or pd.isna(A[t1]):
            continue
        mu, _ = m.predict(feats(A, W, t0), 7)
        errs.append((A[t1] - A[t0]) * 100 - mu)
    if len(errs) < 10:
        return 1.5
    return float(np.clip(np.sqrt(np.mean(np.square(errs))) / m.s[1], 0.6, 4.0))


def run(series, leads=(6, 4, 2, 1), hour_et=16, edge=0.05, train_end="2026-01-01"):
    A, W = aaa_daily().dropna(), spot_daily()
    m = HorizonModel().fit(training_set(end=train_end))
    mk = kalshi_markets(series)
    mk = mk[mk["result"].isin(["yes", "no"]) & (mk["strike_type"] == "greater")]
    c = candles_wm()
    c = c[c["ticker"].isin(mk["ticker"])]
    g = dict(tuple(c.groupby("ticker")))
    rows = []
    for (ev, date), ms in mk.groupby(["event", "date"]):
        for L in leads:
            t = date - pd.Timedelta(days=L)
            if t not in A.index or t < A.index[0] + pd.Timedelta(days=70):
                continue
            snap = (t + pd.Timedelta(hours=hour_et)).tz_localize("America/New_York").tz_convert("UTC")
            f = feats(A, W, t)
            mu, sd = m.predict(f, L)
            sd *= vol_factor(A, W, m, t)
            for _, r in ms.iterrows():
                x = g.get(r["ticker"])
                if x is None:
                    continue
                x = x[(x["ts"] <= snap) & (x["ts"] > snap - pd.Timedelta(hours=8))]
                if x.empty:
                    continue
                q = x.iloc[-1]
                rows.append(dict(event=ev, date=date, lead=L, strike=r["strike"], y=float(r["result"] == "yes"),
                                 bid=q["bid"], ask=q["ask"], mid=(q["bid"] + q["ask"]) / 2,
                                 p_model=np.clip(p_above(A[t], mu, sd, r["strike"]), .005, .995),
                                 A0=A[t], mu=mu, sd=sd, value=r["value"]))
    s = pd.DataFrame(rows)
    fee = lambda q: np.ceil(FEE * q * (1 - q) * 100) / 100
    by = s["p_model"] - s["ask"] - fee(s["ask"]) > edge
    na = 1 - s["bid"]
    bn = (1 - s["p_model"]) - na - fee(na) > edge
    s["trade"] = by | bn
    s["pnl"] = np.where(by, s["y"] - s["ask"] - fee(s["ask"]), 0) + np.where(bn, (1 - s["y"]) - na - fee(na), 0)
    return s


def summary(s):
    out = []
    for L, g in s.groupby("lead"):
        live = g[(g["ask"] > 0.0) & (g["bid"] < 1)]
        live = live[(live["mid"] > 0.02) & (live["mid"] < 0.98) | ((live["p_model"] > 0.02) & (live["p_model"] < 0.98))]
        bm = ((live["p_model"] - live["y"]) ** 2).groupby(live["event"]).sum().mean()
        bk = ((live["mid"] - live["y"]) ** 2).groupby(live["event"]).sum().mean()
        t = g[g["trade"]]
        ev_pnl = t.groupby("event")["pnl"].sum()
        mae_model = (g.groupby("event").apply(lambda e: abs(e["A0"].iloc[0] + e["mu"].iloc[0] / 100 - e["value"].iloc[0])).mean() * 100)
        out.append(dict(lead_days=L, events=g["event"].nunique(), brier_model=round(bm, 3), brier_market=round(bk, 3),
                        trades=len(t), pnl_per_contract=round(t["pnl"].mean(), 3) if len(t) else None,
                        pnl_total=round(t["pnl"].sum(), 2), events_up=f"{(ev_pnl > 0).sum()}/{len(ev_pnl)}",
                        model_mae_c=round(mae_model, 2)))
    return pd.DataFrame(out)


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    for sname, leads in [("KXAAAGASW", (6, 4, 2, 1)), ("KXAAAGASM", (28, 21, 14, 7, 3, 1))]:
        s = run(sname, leads=leads)
        print(sname)
        print(summary(s).to_string(index=False))
