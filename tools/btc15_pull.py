"""One-off history pull for the 15-minute Bitcoin market research (runs in GitHub Actions, which has network).

Pulls, for the last BTC15_DAYS days (default 21):
  1. Kalshi KXBTC15M: series rules, every settled market (strike, result, expiration value, volume)
     and 1-minute candlesticks (yes bid/ask/last, volume) for each market's life.
  2. 1-minute BTC-USD candles from Coinbase and Bitstamp, a free stand-in for the CF Benchmarks
     Real-Time Index (BRTI) the market settles on.
  3. A few order-book snapshots of the open market, for depth.

Writes compressed files under data/btc15/raw/. Research only; nothing here trades.
"""
import datetime as dt
import gzip
import json
import os
import sys
import time

import requests

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "btc15", "raw")
BASES = ["https://api.elections.kalshi.com/trade-api/v2", "https://external-api.kalshi.com/trade-api/v2"]
SERIES = os.environ.get("BTC15_SERIES", "KXBTC15M")
DAYS = int(os.environ.get("BTC15_DAYS", "21"))
S = requests.Session()
S.headers.update({"User-Agent": "dewpoint-research/0.1", "Accept": "application/json"})
KALSHI = BASES[0]


def get(url, params=None, tries=5, ok404=False):
    last = None
    for i in range(tries):
        try:
            r = S.get(url, params=params, timeout=60)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404 and ok404:
                return None
            last = f"HTTP {r.status_code}: {r.text[:300]}"
            if r.status_code in (400, 401, 403, 404):
                break
            if r.status_code == 429:
                time.sleep(3 * (i + 1))
                continue
        except requests.RequestException as e:
            last = str(e)
        time.sleep(2 * (i + 1))
    print(f"  [fail] {url} {params}: {last}")
    return None


def paged(url, key, params, max_pages=200):
    out, cursor = [], None
    for _ in range(max_pages):
        p = dict(params, limit=1000)
        if cursor:
            p["cursor"] = cursor
        j = get(url, p, ok404=True)
        if not j:
            break
        out += j.get(key, [])
        cursor = j.get("cursor")
        if not cursor:
            break
        time.sleep(0.1)
    return out


def ts(s):
    return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


def kalshi():
    global KALSHI
    for b in BASES:
        if get(f"{b}/series/{SERIES}", tries=2):
            KALSHI = b
            break
    print("Kalshi base:", KALSHI)
    series = get(f"{KALSHI}/series/{SERIES}")
    cutoff = get(f"{KALSHI}/historical/cutoff", ok404=True)
    print("cutoff:", cutoff)
    now = int(time.time())
    since = now - DAYS * 86400
    live = paged(f"{KALSHI}/markets", "markets", {"series_ticker": SERIES, "min_close_ts": since})
    hist = paged(f"{KALSHI}/historical/markets", "markets", {"series_ticker": SERIES, "min_close_ts": since}, max_pages=40)
    seen, markets = set(), []
    for src, ms in (("live", live), ("historical", hist)):
        for m in ms:
            if m["ticker"] in seen:
                continue
            try:
                if ts(m.get("close_time")) < since:
                    continue
            except Exception:
                continue
            seen.add(m["ticker"])
            m["_source"] = src
            markets.append(m)
    markets.sort(key=lambda m: m["close_time"])
    print(f"Kalshi {SERIES}: {len(live)} live-endpoint, {len(hist)} historical, {len(markets)} in window")
    with gzip.open(os.path.join(OUT, f"kalshi_{SERIES}_meta.json.gz"), "wt") as f:
        json.dump(dict(series=series, cutoff=cutoff, markets=markets, pulled=dt.datetime.utcnow().isoformat() + "Z"), f)

    path = os.path.join(OUT, f"kalshi_{SERIES}_candles.jsonl.gz")
    n_ok = 0
    with gzip.open(path, "wt") as f:
        for i, m in enumerate(markets):
            t = m["ticker"]
            end = min(ts(m["close_time"]), now)
            start = ts(m["open_time"]) if m.get("open_time") else end - 3600
            start = max(start - 60, end - 2 * 3600)
            p = dict(start_ts=start, end_ts=end + 60, period_interval=1)
            j = None
            if m["_source"] == "live":
                j = get(f"{KALSHI}/series/{SERIES}/markets/{t}/candlesticks", p, tries=3, ok404=True)
            if not j or not j.get("candlesticks"):
                j = get(f"{KALSHI}/historical/markets/{t}/candlesticks", p, tries=2, ok404=True) or j
            c = (j or {}).get("candlesticks") or []
            if c:
                n_ok += 1
            f.write(json.dumps(dict(ticker=t, candles=c)) + "\n")
            if i % 250 == 0:
                print(f"  candles {i}/{len(markets)}")
            time.sleep(0.06)
    print(f"  candles for {n_ok}/{len(markets)} markets")


def orderbooks(n=8, gap=45):
    snaps = []
    for k in range(n):
        ms = (get(f"{KALSHI}/markets", {"series_ticker": SERIES, "status": "open"}) or {}).get("markets", [])
        for m in ms:
            ob = get(f"{KALSHI}/markets/{m['ticker']}/orderbook", {"depth": 0})
            snaps.append(dict(t=time.time(), ticker=m["ticker"], close_time=m.get("close_time"), book=ob,
                              volume=m.get("volume_fp") or m.get("volume")))
        if k < n - 1:
            time.sleep(gap)
    with gzip.open(os.path.join(OUT, f"kalshi_{SERIES}_orderbooks.json.gz"), "wt") as f:
        json.dump(snaps, f)
    print(f"  {len(snaps)} order-book snapshots")


def coinbase(start, end):
    rows = {}
    t = start
    while t < end:
        e = min(t + 300 * 60, end)
        j = get("https://api.exchange.coinbase.com/products/BTC-USD/candles",
                dict(granularity=60, start=dt.datetime.utcfromtimestamp(t).isoformat() + "Z",
                     end=dt.datetime.utcfromtimestamp(e).isoformat() + "Z"))
        for r in j or []:  # [time, low, high, open, close, volume]
            rows[int(r[0])] = r
        t = e
        time.sleep(0.15)
    return [rows[k] for k in sorted(rows)]


def bitstamp(start, end):
    rows = {}
    t = start
    while t < end:
        j = get("https://www.bitstamp.net/api/v2/ohlc/btcusd/", dict(step=60, limit=1000, start=t))
        d = ((j or {}).get("data") or {}).get("ohlc") or []
        if not d:
            break
        for r in d:
            rows[int(r["timestamp"])] = [int(r["timestamp"]), r["low"], r["high"], r["open"], r["close"], r["volume"]]
        t = max(int(r["timestamp"]) for r in d) + 60
        time.sleep(0.2)
    return [rows[k] for k in sorted(rows) if k < end]


def spot():
    end = int(time.time()) // 60 * 60
    start = end - (DAYS + 1) * 86400
    for name, fn in (("coinbase", coinbase), ("bitstamp", bitstamp)):
        rows = fn(start, end)
        print(f"  {name}: {len(rows)} 1-minute candles")
        with gzip.open(os.path.join(OUT, f"btc_1m_{name}.csv.gz"), "wt") as f:
            f.write("t,low,high,open,close,volume\n")
            for r in rows:
                f.write(",".join(str(v) for v in r) + "\n")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    what = sys.argv[1:] or ["kalshi", "spot", "books"]
    if "kalshi" in what:
        kalshi()
    if "spot" in what:
        spot()
    if "books" in what:
        orderbooks()
