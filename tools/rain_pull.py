"""Research pull for the Kalshi daily rain markets (KXRAIN): market metadata,
hourly candlesticks, and archived Open-Meteo day-ahead precipitation forecasts
for each settlement station. Runs in GitHub Actions (the dev container has no
network). Output: data/rain/raw/."""
import datetime as dt
import gzip
import json
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(__file__))
import grid_pull as G  # reuse get/paged/ts helpers

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "rain", "raw")
SERIES = "KXRAIN"
DAYS_BACK = int(os.environ.get("RAIN_DAYS_BACK", "150"))

# Kalshi city code -> (CLI station, lat, lon, LST offset hours)
CITIES = {
    "WPB": ("PBI", 26.683, -80.096, 5), "TTN": ("TTN", 40.277, -74.816, 5),
    "TPA": ("TPA", 27.962, -82.540, 5), "STL": ("STL", 38.753, -90.374, 6),
    "SGF": ("SGF", 37.240, -93.390, 6), "SFO": ("SFO", 37.620, -122.365, 8),
    "SEA": ("SEA", 47.445, -122.314, 8), "SDF": ("SDF", 38.177, -85.730, 5),
    "SATX": ("SAT", 29.534, -98.470, 6), "SAN": ("SAN", 32.734, -117.183, 8),
    "PVD": ("PVD", 41.722, -71.433, 5), "PIT": ("PIT", 40.485, -80.214, 5),
    "PHIL": ("PHL", 39.873, -75.227, 5), "ORL": ("MCO", 28.418, -81.326, 5),
    "OKC": ("OKC", 35.389, -97.601, 6), "NYC": ("NYC", 40.779, -73.969, 5),
    "NOLA": ("MSY", 29.993, -90.251, 6), "MKE": ("MKE", 42.955, -87.904, 6),
    "MIN": ("MSP", 44.883, -93.229, 6), "MIA": ("MIA", 25.788, -80.317, 5),
    "LV": ("LAS", 36.072, -115.163, 8), "LEX": ("LEX", 38.041, -84.606, 5),
    "LAX": ("LAX", 33.938, -118.389, 8), "IND": ("IND", 39.725, -86.282, 5),
    "HOU": ("HOU", 29.646, -95.279, 6), "EWR": ("EWR", 40.683, -74.169, 5),
    "DTW": ("DTW", 42.231, -83.331, 5), "DEN": ("DEN", 39.847, -104.656, 7),
    "DC": ("DCA", 38.848, -77.034, 5), "DAL": ("DFW", 32.898, -97.019, 6),
    "CMH": ("CMH", 39.991, -82.877, 5), "CLL": ("CLL", 30.589, -96.364, 6),
    "CLE": ("CLE", 41.405, -81.853, 5), "CHI": ("ORD", 41.979, -87.905, 6),
    "BOS": ("BOS", 42.361, -71.010, 5), "AUS": ("AUS", 30.183, -97.680, 6),
    "ATL": ("ATL", 33.630, -84.442, 5), "ABQ": ("ABQ", 35.042, -106.616, 7),
}
MODELS = ["gfs_seamless", "ecmwf_ifs025", "icon_seamless", "gem_seamless",
          "ukmo_seamless", "meteofrance_seamless", "jma_seamless"]


def kalshi():
    G.SERIES = SERIES
    cutoff_ts = time.time() - DAYS_BACK * 86400
    live = G.paged(f"{G.KALSHI}/markets", "markets", {"series_ticker": SERIES})
    hist = G.paged(f"{G.KALSHI}/historical/markets", "markets", {"series_ticker": SERIES})
    seen, markets = set(), []
    for src, ms in (("live", live), ("historical", hist)):
        for m in ms:
            if m["ticker"] in seen:
                continue
            seen.add(m["ticker"])
            m["_source"] = src
            markets.append(m)
    print(f"Kalshi {SERIES}: {len(live)} live, {len(hist)} historical, {len(markets)} unique")
    first = min((m.get("open_time") or "9") for m in markets)
    print(f"  earliest open_time {first}")
    slim = [{k: m.get(k) for k in ("ticker", "event_ticker", "open_time", "close_time", "result",
                                   "expiration_value", "volume_fp", "status", "_source",
                                   "rules_primary")} for m in markets]
    with gzip.open(os.path.join(OUT, "kalshi_meta.json.gz"), "wt") as f:
        json.dump(slim, f)
    todo = [m for m in markets if m.get("close_time") and G.ts(m["close_time"]) >= cutoff_ts
            and m.get("status") in ("finalized", "settled", "determined")]
    print(f"  pulling candles for {len(todo)} settled markets in the last {DAYS_BACK} days")
    n_ok = 0
    with gzip.open(os.path.join(OUT, "kalshi_candles.jsonl.gz"), "wt") as f:
        for i, m in enumerate(todo):
            t = m["ticker"]
            end = min(G.ts(m["close_time"]), int(time.time()))
            start = G.ts(m["open_time"]) if m.get("open_time") else end - 4 * 86400
            p = dict(start_ts=start, end_ts=end, period_interval=60)
            j = None
            if m["_source"] == "live":
                j = G.get(f"{G.KALSHI}/series/{SERIES}/markets/{t}/candlesticks", p, tries=2, ok404=True)
            if not j or not j.get("candlesticks"):
                j = G.get(f"{G.KALSHI}/historical/markets/{t}/candlesticks", p, tries=2, ok404=True) or j
            c = (j or {}).get("candlesticks") or []
            n_ok += bool(c)
            f.write(json.dumps(dict(ticker=t, candles=c)) + "\n")
            if i % 300 == 0:
                print(f"  candles {i}/{len(todo)}")
            time.sleep(0.06)
    print(f"  candles for {n_ok}/{len(todo)} markets")


def forecasts():
    end = dt.date.today()
    start = end - dt.timedelta(days=DAYS_BACK + 2)
    out = {}
    for code, (stn, lat, lon, off) in CITIES.items():
        p = dict(latitude=lat, longitude=lon, start_date=start.isoformat(), end_date=end.isoformat(),
                 hourly="precipitation,precipitation_previous_day1,precipitation_previous_day2",
                 models=",".join(MODELS), timezone="GMT", precipitation_unit="inch")
        j = G.get("https://previous-runs-api.open-meteo.com/v1/forecast", p, tries=3)
        if not j:
            # fall back one model at a time so one missing model does not sink the city
            j = {"hourly": {}}
            for mdl in MODELS:
                jj = G.get("https://previous-runs-api.open-meteo.com/v1/forecast",
                           dict(p, models=mdl), tries=2)
                if jj:
                    j["hourly"]["time"] = jj["hourly"]["time"]
                    for k, v in jj["hourly"].items():
                        if k != "time":
                            j["hourly"][f"{k}_{mdl}"] = v
        out[code] = j.get("hourly", {})
        print(f"  forecasts {code}: {len(out[code])} columns")
        time.sleep(0.5)
    with gzip.open(os.path.join(OUT, "openmeteo_prev_runs.json.gz"), "wt") as f:
        json.dump(out, f)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    what = sys.argv[1:] or ["kalshi", "forecasts"]
    if "forecasts" in what:
        forecasts()
    if "kalshi" in what:
        kalshi()
