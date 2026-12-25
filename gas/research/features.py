import numpy as np
import pandas as pd
from load import aaa_daily, yahoo


def frame():
    a = aaa_daily()
    rb = yahoo("RBF", "1d")
    rb.index = rb.index.tz_localize(None).normalize()
    rb = rb[~rb.index.duplicated(keep="last")]["close"]
    # RB known for day D-1 at the D-1 settle; forward-fill weekends/holidays onto calendar days
    idx = pd.date_range(min(a.index[0], rb.index[0]), a.index[-1], freq="D")
    rbc = rb.reindex(idx).ffill()
    df = pd.DataFrame({"A": a.reindex(idx), "RB": rbc}, index=idx)
    df["dA"] = df["A"].diff() * 100                      # target, cents
    L = lambda s, k: s.shift(k)
    df["dA1"] = L(df["dA"], 1)
    df["dA2"] = L(df["dA"], 2)
    rbd = df["RB"].diff() * 100
    df["rb_1"] = L(rbd, 1)                               # RB change on D-1 (cents)
    df["rb_2_4"] = L(rbd, 2) + L(rbd, 3) + L(rbd, 4)
    df["rb_5_10"] = sum(L(rbd, k) for k in range(5, 11))
    df["rb_11_20"] = sum(L(rbd, k) for k in range(11, 21))
    # pass-through gap: retail minus lagged wholesale, vs its own 90-day mean
    spread = (L(df["A"], 1) - L(df["RB"], 3).rolling(5).mean()) * 100
    df["gap"] = spread - spread.rolling(90, min_periods=30).mean()
    dow = df.index.dayofweek
    for k in range(7):
        df[f"dow{k}"] = (dow == k).astype(float)
    df["dow"] = dow
    return df


FEATS = ["dA1", "dA2", "rb_1", "rb_2_4", "rb_5_10", "rb_11_20", "gap"]
