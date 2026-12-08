"""Clean, no-look-ahead forecasts for the rain backtest: specific Open-Meteo model
runs (single-runs API), all 38 KXRAIN stations per request.
  06Z D-1 run  -> compare to the market at 16:00 UTC D-1 (11 AM ET)
  12Z D-1 run  -> compare to the market at 20:00 UTC D-1 (3 PM ET), a later-edition test
Output: data/rain/raw/runs_<HH>Z.json.gz = {run_iso: {city: {time:[], precipitation_<model>:[]}}}"""
import datetime as dt
import gzip
import json
import os
import sys
import time

import requests

START = time.time()
BUDGET = 95 * 60  # whole job, so the commit step always runs

sys.path.insert(0, os.path.dirname(__file__))
from rain_pull import CITIES, OUT

MODELS = ["gfs_seamless", "ecmwf_ifs025", "icon_seamless", "gem_seamless", "ukmo_seamless"]
URL = "https://single-runs-api.open-meteo.com/v1/forecast"
S = requests.Session()
S.headers.update({"User-Agent": "dewpoint-research/0.1"})
CODES = list(CITIES)
CHUNKS = [CODES[i:i + 13] for i in range(0, len(CODES), 13)]


def fetch(run, codes):
    p = dict(latitude=",".join(str(CITIES[c][1]) for c in codes),
             longitude=",".join(str(CITIES[c][2]) for c in codes),
             hourly="precipitation", models=",".join(MODELS), run=run,
             forecast_hours=54, timezone="GMT", precipitation_unit="inch")
    for i in range(4):
        try:
            r = S.get(URL, params=p, timeout=400)
            if r.status_code == 200:
                j = r.json()
                j = j if isinstance(j, list) else [j]
                return {c: jj.get("hourly", {}) for c, jj in zip(codes, j)}
            print(f"  {run} HTTP {r.status_code} {r.text[:200]}")
            if r.status_code == 429:
                time.sleep(60)
            elif r.status_code == 400:
                return {}
        except requests.RequestException as e:
            print(f"  {run} {e}")
        time.sleep(5 * (i + 1))
    return {}


def pull(hour, days):
    path = os.path.join(OUT, f"runs_{hour:02d}Z.json.gz")
    data = json.load(gzip.open(path, "rt")) if os.path.exists(path) else {}
    today = dt.date.today()
    t0 = time.time()
    for k in range(days, 0, -1):
        d = today - dt.timedelta(days=k + 1)  # run day = D-1, so D ranges to yesterday
        run = f"{d.isoformat()}T{hour:02d}:00"
        if run in data and len(data[run]) == len(CODES):
            continue
        got = {}
        for ch in CHUNKS:
            got.update(fetch(run, ch))
        data[run] = got
        print(f"  run {run}: {len(got)} cities ({time.time() - t0:.0f}s)")
        if time.time() - START > BUDGET:
            print("  time budget hit; saving partial")
            break
    with gzip.open(path, "wt") as f:
        json.dump(data, f)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    pull(6, int(os.environ.get("RUNS06_DAYS", "145")))
    pull(12, int(os.environ.get("RUNS12_DAYS", "60")))
