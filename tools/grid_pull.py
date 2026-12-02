"""One-off history pull for the grid desk research (runs in GitHub Actions, which has network).

Pulls:
  1. Kalshi KXTXERCOTPEAKD: series rules, every market (live and historical), and hourly
     candlesticks for each market's life.
  2. Open-Meteo hourly temperatures for nine Texas weather-zone points: the day-1 and day-2
     "previous run" forecasts (what a forecaster had the day before) and the observed reanalysis.

Writes compressed files under data/grid/raw/. Research input only; the daily engine never reads it.
"""
import datetime as dt
import gzip
import json
import os
import sys
import time

import requests

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "grid", "raw")
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
SERIES = os.environ.get("GRID_SERIES", "KXTXERCOTPEAKD")
S = requests.Session()
S.headers.update({"User-Agent": "dewpoint-research/0.1", "Accept": "application/json"})

# One point per ERCOT weather zone (plus San Antonio, the other big South Central city).
POINTS = {
    "COAST_IAH": (29.98, -95.34), "EAST_TYR": (32.35, -95.40), "FWEST_MAF": (31.94, -102.19),
    "NORTH_SPS": (33.99, -98.49), "NCENT_DFW": (32.90, -97.04), "SCENT_AUS": (30.18, -97.68),
    "SCENT_SAT": (29.53, -98.47), "SOUTH_CRP": (27.77, -97.50), "WEST_ABI": (32.41, -99.68),
}


def get(url, params=None, tries=4, ok404=False):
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
                time.sleep(5 * (i + 1))
                continue
        except requests.RequestException as e:
            last = str(e)
        time.sleep(2 * (i + 1))
    print(f"  [fail] {url} {params}: {last}")
    return None


def paged(url, key, params):
    out, cursor = [], None
    while True:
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
    series = get(f"{KALSHI}/series/{SERIES}")
    cutoff = get(f"{KALSHI}/historical/cutoff", ok404=True)
    live = paged(f"{KALSHI}/markets", "markets", {"series_ticker": SERIES})
    hist = paged(f"{KALSHI}/historical/markets", "markets", {"series_ticker": SERIES})
    events = paged(f"{KALSHI}/events", "events", {"series_ticker": SERIES})
    seen, markets = set(), []
    for src, ms in (("live", live), ("historical", hist)):
        for m in ms:
            if m["ticker"] in seen:
                continue
            seen.add(m["ticker"])
            m["_source"] = src
            markets.append(m)
    print(f"Kalshi {SERIES}: {len(live)} live-endpoint markets, {len(hist)} historical, {len(markets)} unique, {len(events)} events")
    with gzip.open(os.path.join(OUT, f"kalshi_{SERIES}_meta.json.gz"), "wt") as f:
        json.dump(dict(series=series, cutoff=cutoff, events=events, markets=markets,
                       pulled=dt.datetime.utcnow().isoformat() + "Z"), f)

    path = os.path.join(OUT, f"kalshi_{SERIES}_candles.jsonl.gz")
    n_ok = 0
    with gzip.open(path, "wt") as f:
        for i, m in enumerate(markets):
            t = m["ticker"]
            try:
                end = ts(m.get("close_time") or m.get("expiration_time"))
                start = ts(m.get("open_time")) if m.get("open_time") else end - 4 * 86400
            except Exception:
                continue
            start = max(start, end - 6 * 86400)
            end = min(end, int(time.time()))
            p = dict(start_ts=start, end_ts=end, period_interval=60)
            j = None
            if m["_source"] == "live":
                j = get(f"{KALSHI}/series/{SERIES}/markets/{t}/candlesticks", p, tries=2, ok404=True)
            if not j or not j.get("candlesticks"):
                j = get(f"{KALSHI}/historical/markets/{t}/candlesticks", p, tries=2, ok404=True) or j
            c = (j or {}).get("candlesticks") or []
            if c:
                n_ok += 1
            f.write(json.dumps(dict(ticker=t, candles=c)) + "\n")
            if i % 200 == 0:
                print(f"  candles {i}/{len(markets)}")
            time.sleep(0.07)
    print(f"  candles for {n_ok}/{len(markets)} markets")


def weather():
    start = dt.date(2024, 1, 1)
    today = dt.date.today()
    names = list(POINTS)
    lats = ",".join(str(POINTS[k][0]) for k in names)
    lons = ",".join(str(POINTS[k][1]) for k in names)
    rows = []
    y = start
    while y < today:
        e = min(dt.date(y.year, 12, 31), today - dt.timedelta(days=1))
        common = dict(latitude=lats, longitude=lons, start_date=y.isoformat(), end_date=e.isoformat(),
                      timezone="America/Chicago", temperature_unit="fahrenheit")
        fc = get("https://previous-runs-api.open-meteo.com/v1/forecast", dict(
            common, hourly="temperature_2m,temperature_2m_previous_day1,temperature_2m_previous_day2,"
                           "dew_point_2m_previous_day1"))
        ob = get("https://archive-api.open-meteo.com/v1/archive", dict(common, hourly="temperature_2m,dew_point_2m"))
        fcl = fc if isinstance(fc, list) else [fc]
        obl = ob if isinstance(ob, list) else [ob]
        for k, a, b in zip(names, fcl, obl):
            if not a:
                continue
            h = a["hourly"]
            obs = {}
            if b:
                obs = {t: (v, d) for t, v, d in zip(b["hourly"]["time"], b["hourly"]["temperature_2m"], b["hourly"]["dew_point_2m"])}
            for j, t in enumerate(h["time"]):
                o = obs.get(t, (None, None))
                rows.append([k, t, h["temperature_2m"][j], h["temperature_2m_previous_day1"][j],
                             h["temperature_2m_previous_day2"][j], h["dew_point_2m_previous_day1"][j], o[0], o[1]])
        print(f"  weather {y}..{e}: {len(rows)} rows so far")
        y = dt.date(y.year + 1, 1, 1)
        time.sleep(1)
    with gzip.open(os.path.join(OUT, "tx_temps_hourly.csv.gz"), "wt") as f:
        f.write("point,time_ct,t_best,t_prev_day1,t_prev_day2,td_prev_day1,t_obs,td_obs\n")
        for r in rows:
            f.write(",".join("" if v is None else str(v) for v in r) + "\n")


def ercot_probe():
    """Can a cloud runner read ERCOT's public MIS reports without a key? Saves the listing for
    the 7-day load forecast (NP3-561-CD) and actual load by forecast zone (NP6-346-CD)."""
    import re
    for rid, name in ((12311, "NP3-561-CD"), (14836, "NP6-346-CD"), (13101, "NP6-345-CD")):
        try:
            r = S.get("https://www.ercot.com/misapp/GetReports.do", params={"reportTypeId": rid}, timeout=60,
                      headers={"Accept": "text/html"})
            ids = re.findall(r"doclookupId=(\d+)", r.text)
            print(f"  ERCOT {name}: HTTP {r.status_code}, {len(r.text)} bytes, {len(ids)} docs")
            if ids:
                z = S.get("https://www.ercot.com/misdownload/servlets/mirDownload", params={"doclookupId": ids[0]}, timeout=60)
                print(f"    first doc: HTTP {z.status_code}, {len(z.content)} bytes, {z.headers.get('content-type')}")
                with open(os.path.join(OUT, f"ercot_{name}_sample.zip"), "wb") as f:
                    f.write(z.content)
        except Exception as e:
            print(f"  ERCOT {name}: {e}")
    for url in ("https://api.ercot.com/api/public-reports/np6-346-cd/act_sys_load_by_fzn",
                "https://www.ercot.com/api/1/services/read/dashboards/loadForecastVsActual.json",
                "https://www.ercot.com/api/1/services/read/dashboards/supply-demand.json"):
        try:
            r = S.get(url, timeout=60)
            print(f"  {url}: HTTP {r.status_code} {r.text[:200]!r}")
            if r.status_code == 200 and "dashboards" in url:
                with open(os.path.join(OUT, "ercot_" + url.rsplit("/", 1)[1]), "w") as f:
                    f.write(r.text)
        except Exception as e:
            print(f"  {url}: {e}")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    what = sys.argv[1:] or os.environ.get("GRID_WHAT", "kalshi weather ercot").split()
    if "kalshi" in what:
        kalshi()
    if "weather" in what:
        weather()
    if "ercot" in what:
        ercot_probe()
