"""Walk-forward forecast of the next AAA national average (cents change), as a distribution."""
import numpy as np
import pandas as pd
from scipy import stats
from features import frame, FEATS

DOWS = [f"dow{k}" for k in range(7)]
DF_T = 5  # Student-t tails


def design(df):
    return np.c_[df[FEATS].fillna(0).values, df[DOWS].values]


def fit(train, ridge=1.0, halflife=None):
    X, y = design(train), train["dA"].values
    w = np.ones(len(y)) if not halflife else 0.5 ** ((len(y) - 1 - np.arange(len(y))) / halflife)
    W = np.sqrt(w)[:, None]
    P = np.eye(X.shape[1]) * ridge
    P[len(FEATS):, len(FEATS):] = 0  # don't shrink the day-of-week intercepts
    b = np.linalg.solve((X * W).T @ (X * W) + P, (X * W).T @ (y * W[:, 0]))
    r = y - X @ b
    # scale by day of week (weekend moves are smaller), shrunk to the overall
    s_all = np.sqrt(np.average(r ** 2, weights=w))
    dow = train["dow"].values
    s_dow = {}
    for k in range(7):
        m = dow == k
        n = m.sum()
        s_k = np.sqrt(np.average(r[m] ** 2, weights=w[m])) if n else s_all
        s_dow[k] = np.sqrt((n * s_k ** 2 + 10 * s_all ** 2) / (n + 10))
    recent = np.sqrt(np.mean(r[-14:] ** 2)) / s_all
    return dict(b=b, s_dow=s_dow, vol=float(np.clip(recent, 0.7, 1.6)))


def predict(m, row):
    x = design(row.to_frame().T.astype(float))[0]
    mu = float(x @ m["b"])
    sd = m["s_dow"][int(row["dow"])] * (0.5 + 0.5 * m["vol"])
    return mu, sd


def prob_above(A_prev, mu, sd, strike):
    """P(A_D > strike) with A_D = A_prev + (mu + sd*t)/100."""
    z = ((strike - A_prev) * 100 - mu) / sd
    scale = np.sqrt((DF_T - 2) / DF_T)  # unit-variance t
    return float(stats.t.sf(z / scale, DF_T))


def walk_forward(min_train=60, **kw):
    df = frame().dropna(subset=["dA", "dA1", "dA2", "rb_1", "rb_2_4", "rb_5_10", "rb_11_20"])
    out = []
    for i in range(min_train, len(df)):
        m = fit(df.iloc[:i], **kw)
        row = df.iloc[i]
        mu, sd = predict(m, row)
        out.append(dict(date=df.index[i], A_prev=df["A"].iloc[i - 1] if df.index[i - 1] == df.index[i] - pd.Timedelta("1D") else np.nan,
                        A=row["A"], dA=row["dA"], mu=mu, sd=sd))
    return pd.DataFrame(out).set_index("date")
