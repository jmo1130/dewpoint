"""Data fetchers: Open-Meteo models and ensembles, NWS forecast and observations,
Kalshi markets, NWS CLI settlement reports. All free, no API keys."""
import datetime as dt
import math
import re
import time

import requests

from .config import USER_AGENT, KALSHI_BASE, DETERMINISTIC_MODELS, ENSEMBLE_MODELS

S = requests.Session()
S.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})


def get_json(url, params=None, tries=3, timeout=30):
    last = None
    for i in range(tries):
        try:
            r = S.get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}: {r.text[:200]}"
            if r.status_code in (400, 404):
                break
        except requests.RequestException as e:
            last = str(e)
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{url} failed: {last}")


def day_window_utc(date, lst_offset):
    """CLI days run midnight-to-midnight local *standard* time, even in summer."""
    start = dt.datetime(date.year, date.month, date.day) - dt.timedelta(hours=lst_offset)
    return start, start + dt.timedelta(hours=24)


def _extremes_in_window(times, values, start, end):
    """(max, min) of the values inside [start, end), or None if under 18 hours are covered."""
    vals = []
    for t, v in zip(times, values):
        if v is None:
            continue
        ts = dt.datetime.fromisoformat(t)
        if start <= ts < end:
            vals.append(v)
    # require most of the day to be covered
    return (max(vals), min(vals)) if len(vals) >= 18 else None


# ---------- Open-Meteo ----------

def openmeteo_deterministic(city, dates, rest_from=None, rest_day=None):
    """Returns {"high": {model: {date: max_F}}, "low": {model: {date: min_F}}} from hourly
    2 m temperature. One request for all
    models; if that fails, falls back to one request per model and skips failures.
    With rest_from (UTC datetime) and rest_day, also "rest": {model: (max_F, min_F)} over the
    rest of rest_day's climate day from that time (logged for same-day research)."""
    base = dict(latitude=city["lat"], longitude=city["lon"], hourly="temperature_2m",
                temperature_unit="fahrenheit", timezone="GMT", past_days=1, forecast_days=4)
    hourly = {}
    try:
        j = get_json("https://api.open-meteo.com/v1/forecast",
                     dict(base, models=",".join(DETERMINISTIC_MODELS)), tries=2)
        h = j.get("hourly", {})
        for m in DETERMINISTIC_MODELS:
            if f"temperature_2m_{m}" in h:
                hourly[m] = (h["time"], h[f"temperature_2m_{m}"])
    except RuntimeError as e:
        print(f"  [warn] combined model request failed, trying one by one: {e}")
        for m in DETERMINISTIC_MODELS:
            try:
                j = get_json("https://api.open-meteo.com/v1/forecast", dict(base, models=m), tries=2)
            except RuntimeError as e2:
                print(f"  [skip] {m}: {e2}")
                continue
            h = j.get("hourly", {})
            key = next((k for k in h if k.startswith("temperature_2m")), None)
            if key:
                hourly[m] = (h["time"], h[key])
    out = {"high": {}, "low": {}, "rest": {}}
    if rest_from is not None and rest_day is not None:
        s0, e0 = day_window_utc(rest_day, city["lst"])
        for m, (times, vals) in hourly.items():
            v = [x for t, x in zip(times, vals) if x is not None
                 and max(s0, rest_from) <= dt.datetime.fromisoformat(t) < e0]
            if v:
                out["rest"][m] = (max(v), min(v))
    for m, (times, vals) in hourly.items():
        out["high"][m], out["low"][m] = {}, {}
        for d in dates:
            s, e = day_window_utc(d, city["lst"])
            v = _extremes_in_window(times, vals, s, e)
            if v is not None:
                out["high"][m][d], out["low"][m][d] = v
    return out


def openmeteo_ensemble(city, dates):
    """Returns {"high": {date: [member_max_F, ...]}, "low": {date: [member_min_F, ...]},
    "paths": {date: [[24 hourly F], ...]}}, pooled across ensemble models. "paths" holds each
    member's hourly temperatures over the climate day (for the members-area fan chart)."""
    out = {"high": {d: [] for d in dates}, "low": {d: [] for d in dates},
           "paths": {d: [] for d in dates}}
    for m in ENSEMBLE_MODELS:
        try:
            j = get_json("https://ensemble-api.open-meteo.com/v1/ensemble", dict(
                latitude=city["lat"], longitude=city["lon"], hourly="temperature_2m",
                models=m, temperature_unit="fahrenheit", timezone="GMT",
                past_days=1, forecast_days=4), tries=2)
        except RuntimeError as e:
            print(f"  [skip] ensemble {m}: {e}")
            continue
        h = j.get("hourly", {})
        for k, series in h.items():
            if not k.startswith("temperature_2m"):
                continue
            for d in dates:
                s, e = day_window_utc(d, city["lst"])
                v = _extremes_in_window(h["time"], series, s, e)
                if v is not None:
                    out["high"][d].append(v[0])
                    out["low"][d].append(v[1])
                    path = _hourly_path(h["time"], series, s)
                    if path:
                        out["paths"][d].append(path)
    return out


def _hourly_path(times, values, start):
    """The 24 hourly values from `start`, or None if any hour is missing."""
    idx = {t: v for t, v in zip(times, values)}
    path = []
    for i in range(24):
        v = idx.get((start + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M"))
        if v is None:
            return None
        path.append(v)
    return path


# ---------- NWS ----------

_points_cache = {}


def nws_forecast(city):
    """Official NWS point forecast: {"high": {date: F}, "low": {date: F}}.
    Highs come from daytime periods. The low for date d is the overnight period that
    starts on the evening of d-1 (the morning low). The climate-day low can also fall late
    on d itself, which this misses; the models cover the whole day."""
    key = (city["lat"], city["lon"])
    if key not in _points_cache:
        p = get_json(f"https://api.weather.gov/points/{city['lat']},{city['lon']}")
        _points_cache[key] = p["properties"]["forecast"]
    f = get_json(_points_cache[key])
    out = {"high": {}, "low": {}}
    for per in f["properties"]["periods"]:
        d = dt.date.fromisoformat(per["startTime"][:10])
        t = per["temperature"]
        if per.get("temperatureUnit") == "C":
            t = t * 9 / 5 + 32
        if per.get("isDaytime"):
            out["high"].setdefault(d, t)
        elif int(per["startTime"][11:13]) >= 12:   # evening start: tonight's low is d+1's
            out["low"].setdefault(d + dt.timedelta(days=1), t)
    return out


def nws_obs_so_far(city, date):
    """Observed extremes at the station since LST midnight of `date`.
    Returns (max_floor, min_ceiling, n_obs): the high can't finish below max_floor and the
    low can't finish above min_ceiling. (None, None, 0) if nothing observed yet."""
    s, e = day_window_utc(date, city["lst"])
    now = dt.datetime.utcnow()
    if now <= s:
        return None, None, 0
    j = get_json(f"https://api.weather.gov/stations/{city['station']}/observations",
                 params={"start": s.strftime("%Y-%m-%dT%H:%M:%SZ")})
    vals = []
    for f in j.get("features", []):
        p = f["properties"]
        ts = dt.datetime.fromisoformat(p["timestamp"].replace("Z", "+00:00")).replace(tzinfo=None)
        if not (s <= ts < e):
            continue
        c = (p.get("temperature") or {}).get("value")
        if c is not None:
            vals.append(c * 9 / 5 + 32)
    if not vals:
        return None, None, 0
    # Many stations report whole-degree C (e.g. 15C covers 58.1-59.9F), so keep the bounds
    # conservative: the true max is at least about max_F - 0.9, the true min at most min_F + 0.9.
    return int(math.floor(max(vals) - 0.4)), int(math.ceil(min(vals) + 0.4)), len(vals)


MONTHS = {m: i for i, m in enumerate(
    ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST",
     "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"], 1)}


def parse_cli(text):
    """Parse an NWS CLI product. Returns (date, {"high": max_F, "low": min_F}) or None.
    Either value may be missing (MM) and is then left out."""
    m = re.search(r"CLIMATE SUMMARY FOR\s+([A-Z]+)\s+(\d{1,2})\s+(\d{4})", text)
    if not m or m.group(1) not in MONTHS:
        return None
    d = dt.date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))
    if re.search(r"VALID\s+(TODAY\s+)?AS\s+OF", text[:m.end() + 400]):
        return None  # intraday report (e.g. "VALID AS OF 0700 AM"): not a full-day high
    vals = {}
    for kind, word in (("high", "MAXIMUM"), ("low", "MINIMUM")):
        mx = re.search(r"^\s*%s\s+(-?\d+|MM)" % word, text, re.M)
        if mx and mx.group(1) != "MM":
            vals[kind] = int(mx.group(1))
    return (d, vals) if vals else None


def nws_cli_reports(city, limit=25):
    """Recent CLI products from api.weather.gov. Returns {date: ({"high":..,"low":..}, issued)}.
    The latest product for a date wins (later issuances correct earlier ones)."""
    j = get_json(f"https://api.weather.gov/products/types/CLI/locations/{city['cli']}")
    out = {}
    for item in j.get("@graph", [])[:limit]:
        try:
            p = get_json(item["@id"])
        except RuntimeError:
            continue
        r = parse_cli(p.get("productText", ""))
        if r:
            d, vals = r
            issued = p.get("issuanceTime", "")
            if d not in out or issued > out[d][1]:
                out[d] = (vals, issued)
    return out


def iem_cli(city, year):
    """Fallback: Iowa Environmental Mesonet archive of CLI reports. {date: max_F}."""
    j = get_json("https://mesonet.agron.iastate.edu/json/cli.py",
                 params={"station": city["station"], "year": year})
    out = {}
    for r in j.get("results", []):
        hi = r.get("high")
        if hi in (None, "M", "") or r.get("valid") is None:
            continue
        try:
            out[dt.date.fromisoformat(r["valid"])] = int(hi)
        except (ValueError, TypeError):
            pass
    return out


# ---------- Kalshi ----------

MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def kalshi_event_ticker(series, date):
    return f"{series}-{date.strftime('%y')}{MON[date.month - 1]}{date.day:02d}"


def _cents(m, field):
    """Kalshi has served prices both as integer cents and as *_dollars strings."""
    v = m.get(field)
    if v is not None:
        return float(v)
    v = m.get(field + "_dollars")
    if v not in (None, ""):
        return float(v) * 100
    return None


def kalshi_brackets(series, date):
    """Returns list of brackets for the event, each with integer lo/hi (inclusive,
    None = open-ended) and market prices in cents."""
    ev = kalshi_event_ticker(series, date)
    j = get_json(f"{KALSHI_BASE}/markets", params={"event_ticker": ev, "limit": 100})
    out = []
    for m in j.get("markets", []):
        st = m.get("strike_type")
        fl, cp = m.get("floor_strike"), m.get("cap_strike")
        if st == "between":
            lo, hi = int(round(fl)), int(round(cp))
        elif st in ("greater", "greater_or_equal"):
            lo, hi = int(round(fl)) + (1 if st == "greater" else 0), None
        elif st in ("less", "less_or_equal"):
            lo, hi = None, int(round(cp)) - (1 if st == "less" else 0)
        else:
            print(f"  [warn] unknown strike_type {st} on {m.get('ticker')}")
            continue
        out.append(dict(
            ticker=m["ticker"], label=m.get("yes_sub_title") or m.get("subtitle") or "",
            lo=lo, hi=hi, status=m.get("status"), result=m.get("result"),
            yes_bid=_cents(m, "yes_bid"), yes_ask=_cents(m, "yes_ask"),
            last=_cents(m, "last_price"),
            volume=int(float(m.get("volume_fp") or m.get("volume") or 0)),
            expiration_value=m.get("expiration_value"),
        ))
    out.sort(key=lambda b: (b["lo"] if b["lo"] is not None else -999))
    return ev, out


def kalshi_series_list():
    j = get_json(f"{KALSHI_BASE}/series", params={"category": "Climate and Weather"})
    return j.get("series", [])
