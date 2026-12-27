"""Research pull for the "fresher data" test (runs in GitHub Actions, which can reach these hosts).

For the engine's 18 cities, daily highs and lows, from START to yesterday:
  kalshi: every settled bracket plus its hourly bid/ask/last closes, so a forecast made at time T
          can be compared with the quotes at the same T.
  obs:    raw METARs (time-stamped station observations) from the Iowa Environmental Mesonet.

Writes data/fresh/raw/*.gz. Research input only; the daily engine never reads it.
"""
import csv
import datetime as dt
import gzip
import io
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
import grid_pull as G  # reuse get/paged/ts helpers
from dewpoint.config import CITIES

OUT = os.path.join(HERE, "..", "data", "fresh", "raw")
START = dt.date.fromisoformat(os.environ.get("FRESH_START", "2026-09-01"))
END = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def event_date(ticker):
    """Climate day of a daily event; date.min for tickers that aren't in the daily format."""
    s = ticker.split("-")[1]
    if len(s) != 7 or s[2:5] not in MON:
        return dt.date.min
    return dt.date(2000 + int(s[:2]), MON.index(s[2:5]) + 1, int(s[5:7]))


def cents(d, *keys):
    """Close price in cents from a candle's sub-dict, whichever field style Kalshi returned."""
    for k in keys:
        v = (d or {}).get(k)
        if v not in (None, ""):
            return round(float(v) * (100 if k.endswith("_dollars") or isinstance(v, str) else 1), 1)
    return None


def slim(cs):
    return [[c["end_period_ts"],
             cents(c.get("yes_bid"), "close_dollars", "close"),
             cents(c.get("yes_ask"), "close_dollars", "close"),
             cents(c.get("price"), "close_dollars", "close"),
             float(c.get("volume_fp") or c.get("volume") or 0)] for c in cs]


def candles(m):
    """Hourly candles for one market (slow path)."""
    t, series = m["ticker"], m["_series"]
    p = dict(start_ts=G.ts(m["open_time"]), end_ts=G.ts(m["close_time"]) + 3600, period_interval=60)
    urls = [f"{G.KALSHI}/series/{series}/markets/{t}/candlesticks",
            f"{G.KALSHI}/historical/markets/{t}/candlesticks"]
    if m["_source"] != "live":
        urls.reverse()
    for u in urls:
        j = G.get(u, p, tries=5, ok404=True)
        if j and j.get("candlesticks"):
            return slim(j["candlesticks"])
    return []


def event_candles(ms):
    """{ticker: candles} for one event's markets in a single request, else one market at a time."""
    got = {}
    if ms[0]["_source"] == "live":
        p = dict(market_tickers=",".join(m["ticker"] for m in ms), period_interval=60,
                 start_ts=min(G.ts(m["open_time"]) for m in ms),
                 end_ts=max(G.ts(m["close_time"]) for m in ms) + 3600)
        j = G.get(f"{G.KALSHI}/markets/candlesticks", p, tries=5, ok404=True) or {}
        for x in j.get("markets", []):
            if x.get("candlesticks"):
                got[x["market_ticker"]] = slim(x["candlesticks"])
    return {m["ticker"]: got.get(m["ticker"]) or candles(m) for m in ms}, len(got)


def kalshi(shard=0, shards=1):
    todo = []
    for key, c in list(CITIES.items())[shard::shards]:
        for kind, series in (("high", c["series"]), ("low", c["low_series"])):
            seen = {}
            for src, url in (("live", "markets"), ("historical", "historical/markets")):
                for m in G.paged(f"{G.KALSHI}/{url}", "markets", {"series_ticker": series}):
                    seen.setdefault(m["ticker"], dict(m, _source=src, _series=series))
            keep = [m for m in seen.values() if START <= event_date(m["event_ticker"]) <= END
                    and m.get("result") in ("yes", "no")]
            for m in keep:
                m.update(_city=key, _kind=kind)
            print(f"{series}: {len(seen)} markets, {len(keep)} in range", flush=True)
            todo += keep
    events = {}
    for m in todo:
        events.setdefault(m["event_ticker"], []).append(m)
    events = list(events.values())
    ok = fast = 0
    t0 = time.time()
    with gzip.open(os.path.join(OUT, f"kalshi_{shard}.jsonl.gz"), "wt") as f, \
            ThreadPoolExecutor(4) as ex:
        for i, (ms, (cs, n)) in enumerate(zip(events, ex.map(event_candles, events))):
            fast += n
            for m in ms:
                c = cs[m["ticker"]]
                ok += bool(c)
                f.write(json.dumps(dict(
                    city=m["_city"], kind=m["_kind"], date=event_date(m["event_ticker"]).isoformat(),
                    ticker=m["ticker"], type=m.get("strike_type"), floor=m.get("floor_strike"),
                    cap=m.get("cap_strike"), result=m["result"], value=m.get("expiration_value"),
                    open=m["open_time"], close=m["close_time"], c=c), separators=(",", ":")) + "\n")
            if i % 50 == 0:
                print(f"  events {i}/{len(events)}, {ok} markets ok, {fast} in bulk, "
                      f"{time.time() - t0:.0f}s", flush=True)
    print(f"candles for {ok}/{len(todo)} markets")


def obs():
    s, e = START - dt.timedelta(days=1), END + dt.timedelta(days=2)
    with gzip.open(os.path.join(OUT, "metar.csv.gz"), "wt", newline="") as f:
        w = csv.writer(f)
        for key, c in CITIES.items():
            p = [("station", c["station"][1:]), ("data", "tmpf"), ("data", "metar"),
                 ("year1", s.year), ("month1", s.month), ("day1", s.day),
                 ("year2", e.year), ("month2", e.month), ("day2", e.day),
                 ("tz", "Etc/UTC"), ("format", "onlycomma"), ("missing", "M"),
                 ("report_type", 3), ("report_type", 4)]
            for k in range(6):
                r = G.S.get("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py",
                            params=p, timeout=180)
                if r.status_code == 200 and len(r.text) > 1000:
                    break
                print(f"  {key} HTTP {r.status_code}: {r.text[:200]}")
                time.sleep(15 * (k + 1))
            rows = list(csv.DictReader(io.StringIO(r.text)))
            for x in rows:
                w.writerow([key, x["valid"], x["tmpf"], x["metar"]])
            print(f"{key}: {len(rows)} obs", flush=True)
            time.sleep(3)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    if sys.argv[1] == "obs":
        obs()
    else:  # kalshi SHARD SHARDS
        kalshi(int(sys.argv[2]), int(sys.argv[3]))
