"""Load the raw research pulls into pandas frames."""
import collections
import datetime as dt
import gzip
import json
import os

import pandas as pd

RAW = os.path.join(os.path.dirname(__file__), "..", "data", "raw")


def _j(name):
    with gzip.open(os.path.join(RAW, name + ".json.gz"), "rt") as f:
        return json.load(f)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def kalshi_markets(series="KXAAAGASD"):
    ms = {m["ticker"]: m for m in _j("kalshi_gas_markets")[series]}.values()
    rows = []
    for m in ms:
        try:
            d = dt.datetime.strptime(m["event_ticker"].split("-")[1][:7], "%y%b%d").date()
        except ValueError:
            continue
        rows.append(dict(date=pd.Timestamp(d), ticker=m["ticker"], event=m["event_ticker"],
                         strike=m.get("floor_strike"), strike_type=m.get("strike_type"),
                         result=m.get("result"),
                         value=_num(m.get("expiration_value")),
                         open_time=pd.Timestamp(m["open_time"]), close_time=pd.Timestamp(m["close_time"]),
                         volume=float(m.get("volume_fp") or 0)))
    return pd.DataFrame(rows)


def aaa_daily(series="KXAAAGASD"):
    """Settled AAA value per date, from Kalshi expiration values (consecutive days only)."""
    m = kalshi_markets(series).dropna(subset=["value"])
    s = m.groupby("date")["value"].first().sort_index()
    s = s[s.index >= "2026-03-01"]
    return s.asfreq("D")


def candles(series_markets=None):
    """Hourly candles: DataFrame(ticker, ts, bid_close, ask_close, price_close, volume)."""
    c = _j("kalshi_gas_candles")
    rows = []
    for t, cs in c.items():
        for x in cs:
            yb = x.get("yes_bid") or {}
            ya = x.get("yes_ask") or {}
            pr = x.get("price") or {}
            f = lambda d, k: float(d[k]) if d.get(k) not in (None, "") else None
            rows.append(dict(ticker=t, ts=pd.Timestamp(x["end_period_ts"], unit="s", tz="UTC"),
                             bid=f(yb, "close_dollars"), ask=f(ya, "close_dollars"),
                             last=f(pr, "close_dollars"), mean=f(pr, "mean_dollars"),
                             volume=float(x.get("volume_fp") or x.get("volume") or 0)))
    return pd.DataFrame(rows)


def yahoo(sym="RBF", iv="1d"):
    r = _j(f"yahoo_{sym}_{iv}")["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    df = pd.DataFrame({"open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"],
                       "volume": q["volume"]},
                      index=pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert("America/New_York"))
    return df.dropna(subset=["close"])
