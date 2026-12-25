"""Multi-day model: change in the national retail average over the next H days, trained on
EIA weekly retail (1990s on) and Gulf Coast spot gasoline, applied to AAA daily values."""
import base64
import gzip
import io
import json
import os

import numpy as np
import pandas as pd

from load import RAW, aaa_daily


def _eia(name):
    with gzip.open(os.path.join(RAW, name + ".json.gz"), "rt") as f:
        b = base64.b64decode(json.load(f))
    d = pd.read_excel(io.BytesIO(b), sheet_name="Data 1", skiprows=2)
    d.columns = ["date", "v"]
    return d.set_index(pd.to_datetime(d["date"]))["v"].astype(float).sort_index()


def spot_daily():
    s = _eia("eia_conv_gulf_spot_daily")
    return s.asfreq("D").ffill()


def eia_weekly():
    return _eia("eia_retail_weekly_us")


def feats(A, W, t):
    """Features at day t from a retail series A (indexed by date, any freq with t in it) and
    daily wholesale W known through t-1."""
    w = lambda k: W.get(t - pd.Timedelta(days=k), np.nan)
    a = lambda k: A.get(t - pd.Timedelta(days=k), np.nan)
    f = dict(
        dA7=(a(0) - a(7)) * 100,
        w1_7=(w(1) - w(8)) * 100,
        w8_14=(w(8) - w(15)) * 100,
        w15_28=(w(15) - w(29)) * 100,
        # pass-through gap: retail minus wholesale (14-day avg), in cents
        spread=(a(0) - np.nanmean([w(k) for k in range(1, 15)])) * 100,
    )
    return f


def training_set(horizons_wk=(1, 2, 3, 4, 5), start="2005-01-01", end=None):
    A, W = eia_weekly(), spot_daily()
    rows = []
    for t in A.index[(A.index >= start) & ((A.index < end) if end else True)]:
        f = feats(A, W, t)
        for h in horizons_wk:
            t2 = t + pd.Timedelta(weeks=h)
            if t2 in A.index:
                rows.append(dict(f, t=t, h=h, y=(A[t2] - A[t]) * 100))
    d = pd.DataFrame(rows).dropna()
    # spread anomaly vs trailing 1-year mean (seasonal grade switch, taxes drift)
    sp = d.drop_duplicates("t").set_index("t")["spread"]
    d["gap"] = d["t"].map(sp - sp.rolling(52, min_periods=20).mean())
    return d.dropna()


_SP = None


def add_gap(f, t):
    """gap = today's spread minus the trailing 52-week mean of EIA Monday spreads (as in training)."""
    global _SP
    if _SP is None:
        A, W = eia_weekly(), spot_daily()
        _SP = pd.Series({u: feats(A, W, u)["spread"] for u in A.index[A.index >= "2004-01-01"]}).dropna()
    hist = _SP[(_SP.index < t) & (_SP.index >= t - pd.Timedelta(days=364))]
    f["gap"] = f["spread"] - hist.mean()
    return f


COLS = ["dA7", "w1_7", "w8_14", "w15_28", "gap"]


class HorizonModel:
    def fit(self, d, halflife_yrs=6):
        self.b, self.s = {}, {}
        age = (d["t"].max() - d["t"]).dt.days / 365
        wts = 0.5 ** (age / halflife_yrs)
        for h, g in d.groupby("h"):
            X = np.c_[np.ones(len(g)), g[COLS].values]
            w = np.sqrt(wts[g.index].values)[:, None]
            b = np.linalg.lstsq(X * w, g["y"].values * w[:, 0], rcond=None)[0]
            r = g["y"].values - X @ b
            self.b[h] = b
            # robust scale, and a regime term: vol scales with recent wholesale moves
            self.s[h] = 1.4826 * np.median(np.abs(r))
        return self

    def predict(self, f, days):
        """Mean and sd of the change in cents over `days` days (interpolated in weeks)."""
        x = np.r_[1, [f[c] for c in COLS]]
        hw = np.clip(days / 7, 0, max(self.b))
        lo = int(np.floor(hw)); hi = lo + 1
        get = lambda h: (0.0, 0.0) if h == 0 else (float(x @ self.b[h]), self.s[h])
        if hi > max(self.b):
            return get(max(self.b))
        (m0, s0), (m1, s1) = get(lo), get(hi)
        fr = hw - lo
        return m0 + fr * (m1 - m0), np.sqrt(s0 ** 2 + fr * (s1 ** 2 - s0 ** 2))
