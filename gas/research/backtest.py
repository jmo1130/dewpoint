"""Grade the model against Kalshi settlements and against the market's own prices."""
import numpy as np
import pandas as pd
from load import kalshi_markets, candles
from model import walk_forward, prob_above

FEE = 0.07  # Kalshi taker fee: ceil(0.07 * C * P * (1-P)) cents


def market_snapshot(c, mk, hour_et):
    """Mid / bid / ask per market at the given ET hour on the day before the date."""
    mk = mk.copy()
    snap_ts = (mk["date"] - pd.Timedelta("1D") + pd.Timedelta(hours=hour_et)).dt.tz_localize("America/New_York").dt.tz_convert("UTC")
    mk["snap"] = snap_ts
    c = c.sort_values("ts")
    rows = []
    g = dict(tuple(c.groupby("ticker")))
    for _, m in mk.iterrows():
        x = g.get(m["ticker"])
        if x is None:
            continue
        x = x[x["ts"] <= m["snap"]]
        x = x.dropna(subset=["bid", "ask"])
        if x.empty:
            continue
        last = x.iloc[-1]
        if last["ts"] < m["snap"] - pd.Timedelta(hours=6):
            continue
        rows.append(dict(ticker=m["ticker"], bid=last["bid"], ask=last["ask"]))
    s = pd.DataFrame(rows)
    out = mk.merge(s, on="ticker")
    out["mid"] = (out["bid"] + out["ask"]) / 2
    return out


def run(hour_et=16, sd_mult=1.2, edge=0.05, **kw):
    wf = walk_forward(**kw)
    mk = kalshi_markets()
    mk = mk[(mk["strike_type"] == "greater") & mk["result"].isin(["yes", "no"])]
    mk = mk[mk["date"].isin(wf.index)]
    snap = market_snapshot(candles(), mk, hour_et)
    snap["y"] = (snap["result"] == "yes").astype(float)
    p = []
    for _, r in snap.iterrows():
        f = wf.loc[r["date"]]
        p.append(prob_above(f["A_prev"], f["mu"], f["sd"] * sd_mult, r["strike"]))
    snap["p_model"] = np.clip(p, 0.005, 0.995)
    snap["p_mkt"] = snap["mid"].clip(0.005, 0.995)
    # trades: take the ask when the model sees an edge after fees
    fee = lambda q: np.ceil(FEE * q * (1 - q) * 100) / 100
    buy_yes = snap["p_model"] - snap["ask"] - fee(snap["ask"]) > edge
    no_ask = 1 - snap["bid"]
    buy_no = (1 - snap["p_model"]) - no_ask - fee(no_ask) > edge
    snap["pnl"] = np.where(buy_yes, snap["y"] - snap["ask"] - fee(snap["ask"]), 0.0) + \
                  np.where(buy_no, (1 - snap["y"]) - no_ask - fee(no_ask), 0.0)
    snap["trade"] = buy_yes | buy_no
    return wf, snap


def summary(snap):
    s = snap[(snap["ask"] > 0) & (snap["bid"] < 1)]  # live quotes only
    b_mod = ((s["p_model"] - s["y"]) ** 2).groupby(s["date"]).sum().mean()
    b_mkt = ((s["p_mkt"] - s["y"]) ** 2).groupby(s["date"]).sum().mean()
    t = snap[snap["trade"]]
    return dict(days=s["date"].nunique(), strikes=len(s), brier_model=round(b_mod, 3), brier_market=round(b_mkt, 3),
                trades=len(t), pnl_per_contract=round(t["pnl"].mean(), 4) if len(t) else None,
                total_pnl=round(t["pnl"].sum(), 2), win_days=round((t.groupby("date")["pnl"].sum() > 0).mean(), 2) if len(t) else None)


if __name__ == "__main__":
    for h in [9, 12, 16, 20, 23]:
        wf, snap = run(hour_et=h)
        print(h, summary(snap))
