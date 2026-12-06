"""Grid desk: ERCOT daily peak load (Kalshi KXTXERCOTPEAKD). Research stage.

The market: a ladder of "above X MW" contracts on the highest hourly TOTAL in ERCOT's first
"Actual System Load by Forecast Zone" report (NP6-346-CD) for the operating day. Each event is
listed under the *next* calendar date (KXTXERCOTPEAKD-26DEC03 is operating day Dec 2), opens at
midnight Central and trades through the operating day.

What this module does each daily run (11 AM ET):
  1. settle: record the peak for recent operating days (Kalshi's expiration value, else ERCOT).
  2. log:    record tomorrow's peak forecast and the probability for each Kalshi strike.
  3. score:  compare the logged probabilities with the market's own price at 2 AM Central on the
             operating day (its first liquid hour) and with the outcome; write reports/grid_scorecard.md.

Nothing here feeds the public site.
"""
import csv
import datetime as dt
import io
import json
import math
import os
import re
import zipfile

from . import sources as src
from .config import KALSHI_BASE
from .db import connect, ROOT

SERIES = "KXTXERCOTPEAKD"
HIST_CSV = os.path.join(ROOT, "data", "grid", "ercot_hourly.csv")
REPORTS = os.environ.get("DEWPOINT_REPORTS", os.path.join(ROOT, "reports"))
DASHBOARD = "https://www.ercot.com/api/1/services/read/dashboards/loadForecastVsActual.json"
MIS_LIST = "https://www.ercot.com/misapp/GetReports.do"
MIS_DOC = "https://www.ercot.com/misdownload/servlets/mirDownload"
ACTUAL_FZ_REPORT = 14836      # NP6-346-CD, the settlement report

SIGMA_WINDOW_DAYS = 365
SIGMA_SCALE = 1.25            # mean absolute error -> standard deviation (normal)
SIGMA_FLOOR_PCT = 0.012
BENCH_HOUR_CT = 2             # market price used as the benchmark: 2 AM Central on the operating day
EDGE_MIN = 0.10               # paper trade when the model differs from the price by this after fees

SCHEMA = """
CREATE TABLE IF NOT EXISTS grid_forecasts (
  id INTEGER PRIMARY KEY, run_ts TEXT NOT NULL, op_day TEXT NOT NULL, lead INTEGER NOT NULL,
  event_ticker TEXT, fc_peak REAL, fc_peak_he INTEGER, mu REAL, sigma REAL, source TEXT);
CREATE TABLE IF NOT EXISTS grid_strikes (
  forecast_id INTEGER NOT NULL REFERENCES grid_forecasts(id), ticker TEXT NOT NULL, strike REAL,
  model_p REAL, yes_bid REAL, yes_ask REAL,
  bench_bid REAL, bench_ask REAL);          -- market at BENCH_HOUR_CT on the operating day, filled at scoring
CREATE TABLE IF NOT EXISTS grid_settlements (
  op_day TEXT PRIMARY KEY, peak REAL NOT NULL, kalshi_value REAL, ercot_value REAL, source TEXT, fetched_ts TEXT);
CREATE TABLE IF NOT EXISTS grid_hourly (
  op_day TEXT NOT NULL, he INTEGER NOT NULL, fc_da REAL, actual REAL, PRIMARY KEY (op_day, he));
"""

MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def _con():
    con = connect()
    con.executescript(SCHEMA)
    return con


def event_ticker(op_day):
    d = op_day + dt.timedelta(days=1)
    return f"{SERIES}-{d.strftime('%y')}{MON[d.month - 1]}{d.day:02d}"


def central_now():
    """Central prevailing time without tz data: CDT from the 2nd Sunday of March to the 1st Sunday of November."""
    u = dt.datetime.utcnow()
    y = u.year
    mar = dt.datetime(y, 3, 8) + dt.timedelta(days=(6 - dt.date(y, 3, 8).weekday()) % 7, hours=8)
    nov = dt.datetime(y, 11, 1) + dt.timedelta(days=(6 - dt.date(y, 11, 1).weekday()) % 7, hours=7)
    return u - dt.timedelta(hours=5 if mar <= u < nov else 6)


# ---------- model ----------

def norm_sf(z):
    return 0.5 * math.erfc(z / math.sqrt(2))


def p_above(mu, sigma, strike):
    return norm_sf((strike - mu) / sigma)


def history():
    """Daily (fc_peak, actual_peak) from the committed ERCOT history plus what the run has logged since."""
    days = {}
    with open(HIST_CSV) as f:
        for r in csv.DictReader(f):
            d = days.setdefault(r["op_day"], {})
            d[int(r["he"])] = (float(r["fc_da"]) if r["fc_da"] else None, float(r["actual"]) if r["actual"] else None)
    try:
        for op, he, fc, act in _con().execute("SELECT op_day, he, fc_da, actual FROM grid_hourly"):
            days.setdefault(op, {})[he] = (fc, act)
    except Exception:
        pass
    out = {}
    for op, hrs in days.items():
        fc = [v[0] for v in hrs.values() if v[0] is not None]
        ac = [v[1] for v in hrs.values() if v[1] is not None]
        if len(fc) >= 23 and len(ac) >= 23:
            out[op] = (max(fc), max(ac))
    return dict(sorted(out.items()))


def sigma_for(fc_peak, before_day, hist=None):
    """Spread from ERCOT's own day-ahead peak error over the trailing year (as a share of the peak)."""
    hist = hist or history()
    lo = (before_day - dt.timedelta(days=SIGMA_WINDOW_DAYS)).isoformat()
    hi = (before_day - dt.timedelta(days=1)).isoformat()
    rel = [abs(a - f) / f for d, (f, a) in hist.items() if lo <= d <= hi]
    pct = (sum(rel) / len(rel) * SIGMA_SCALE) if len(rel) >= 60 else 0.028
    return max(pct, SIGMA_FLOOR_PCT) * fc_peak


# ---------- ERCOT ----------

def ercot_dashboard():
    j = src.get_json(DASHBOARD)
    out = {}
    for key in ("previousDay", "currentDay", "nextDay"):
        blk = j.get(key) or {}
        if not blk.get("data"):
            continue
        day = blk["dayDate"][:10]
        out[key] = dict(day=day, hours={
            int(h["hourEnding"]): dict(cur=h.get("currentLoadForecast"), da=h.get("dayAheadForecast"),
                                       act=h.get("systemLoad")) for h in blk["data"]})
    return out


def ercot_actual_peak(op_day):
    """Highest hourly TOTAL in the first NP6-346-CD report for the day (Kalshi's settlement source)."""
    r = src.S.get(MIS_LIST, params={"reportTypeId": ACTUAL_FZ_REPORT}, timeout=60)
    ids = re.findall(r"doclookupId=(\d+)", r.text)
    stamp = op_day.strftime("%m/%d/%Y")
    for doc in ids[:10]:
        z = src.S.get(MIS_DOC, params={"doclookupId": doc}, timeout=60)
        try:
            zf = zipfile.ZipFile(io.BytesIO(z.content))
            rows = list(csv.DictReader(io.TextIOWrapper(zf.open(zf.namelist()[0]))))
        except Exception:
            continue
        vals = [float(x["TOTAL"]) for x in rows if x.get("OperDay") == stamp]
        if len(vals) >= 23:
            return max(vals)
    return None


# ---------- Kalshi ----------

def kalshi_strikes(op_day):
    ev = event_ticker(op_day)
    j = src.get_json(f"{KALSHI_BASE}/markets", params={"event_ticker": ev, "limit": 100})
    out = []
    for m in j.get("markets", []):
        if m.get("strike_type") not in ("greater", "greater_or_equal"):
            continue
        out.append(dict(ticker=m["ticker"], strike=float(m["floor_strike"]),
                        yes_bid=src._cents(m, "yes_bid"), yes_ask=src._cents(m, "yes_ask"),
                        status=m.get("status"), result=m.get("result"),
                        expiration_value=m.get("expiration_value")))
    return ev, sorted(out, key=lambda x: x["strike"])


def kalshi_price_at(ticker, when_utc):
    """Yes bid/ask (cents) from the hourly candle that closes at or just before when_utc."""
    end = int(when_utc.replace(tzinfo=dt.timezone.utc).timestamp())
    p = dict(start_ts=end - 6 * 3600, end_ts=end, period_interval=60)
    for url in (f"{KALSHI_BASE}/series/{SERIES}/markets/{ticker}/candlesticks",
                f"{KALSHI_BASE}/historical/markets/{ticker}/candlesticks"):
        try:
            c = src.get_json(url, params=p, tries=2).get("candlesticks") or []
        except Exception:
            continue
        if c:
            k = c[-1]
            f = lambda side: (float(k[side]["close_dollars"]) * 100) if k.get(side, {}).get("close_dollars") not in (None, "") else None
            return f("yes_bid"), f("yes_ask")
    return None, None


# ---------- daily steps ----------

def settle(days_back=7):
    con = _con()
    today = central_now().date()
    dash = {}
    try:
        dash = ercot_dashboard()
    except Exception as e:
        print(f"  [warn] ERCOT dashboard: {e}")
    # keep the hourly forecast/actual record going (the day-ahead forecast as ERCOT reports it)
    for blk in dash.values():
        for he, h in blk["hours"].items():
            if h["act"] is not None or h["da"] is not None:
                con.execute("INSERT OR REPLACE INTO grid_hourly VALUES (?,?,?,?)",
                            (blk["day"], he, h["da"], h["act"] if blk is not dash.get("nextDay") else None))
    for back in range(1, days_back + 1):
        d = today - dt.timedelta(days=back)
        kv = ev = None
        try:
            _, strikes = kalshi_strikes(d)
            vals = [s["expiration_value"] for s in strikes if s.get("expiration_value")]
            if vals:
                kv = float(str(vals[0]).replace(",", "").replace("MW", "").strip())
        except Exception as e:
            print(f"  [warn] Kalshi {d}: {e}")
        if kv is None and back <= 3:
            try:
                ev = ercot_actual_peak(d)
            except Exception as e:
                print(f"  [warn] ERCOT NP6-346 {d}: {e}")
        peak = kv if kv is not None else ev
        if peak is None:
            continue
        con.execute("INSERT OR REPLACE INTO grid_settlements VALUES (?,?,?,?,?,?)",
                    (d.isoformat(), peak, kv, ev, "kalshi" if kv is not None else "ercot", dt.datetime.utcnow().isoformat()))
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM grid_settlements").fetchone()[0]
    print(f"grid: {n} operating days settled")


def run(dry=False, force=False):
    """Logs tomorrow's peak forecast (the market opens at midnight Central)."""
    con = _con()
    now_ct = central_now()
    op_day = now_ct.date() + dt.timedelta(days=1)
    if not dry and not force and con.execute("SELECT 1 FROM grid_forecasts WHERE op_day=?", (op_day.isoformat(),)).fetchone():
        print(f"grid: forecast for {op_day} already logged"); return
    dash = ercot_dashboard()
    blk = dash.get("nextDay")
    if not blk or blk["day"] != op_day.isoformat():
        print(f"grid: ERCOT has no forecast for {op_day} yet"); return
    fc = {he: (h["cur"] or h["da"]) for he, h in blk["hours"].items() if (h["cur"] or h["da"])}
    he_pk = max(fc, key=fc.get)
    fc_peak = fc[he_pk]
    mu = fc_peak
    sigma = sigma_for(fc_peak, op_day)
    ev, strikes = kalshi_strikes(op_day)
    print(f"grid {op_day}: ERCOT peak {fc_peak:,.0f} MW at HE{he_pk}; mu {mu:,.0f}, sigma {sigma:,.0f}; {len(strikes)} strikes")
    for s in strikes:
        p = p_above(mu, sigma, s["strike"])
        print(f"   above {s['strike']:>8,.0f}  model {p * 100:5.1f}%  bid/ask {s['yes_bid']}/{s['yes_ask']}")
    if dry:
        return
    run_ts = dt.datetime.utcnow().isoformat(timespec="seconds") + "Z"
    cur = con.execute("INSERT INTO grid_forecasts (run_ts, op_day, lead, event_ticker, fc_peak, fc_peak_he, mu, sigma, source)"
                      " VALUES (?,?,?,?,?,?,?,?,?)", (run_ts, op_day.isoformat(), 1, ev, fc_peak, he_pk, mu, sigma, "ercot_dashboard"))
    for s in strikes:
        con.execute("INSERT INTO grid_strikes (forecast_id, ticker, strike, model_p, yes_bid, yes_ask) VALUES (?,?,?,?,?,?)",
                    (cur.lastrowid, s["ticker"], s["strike"], p_above(mu, sigma, s["strike"]), s["yes_bid"], s["yes_ask"]))
    con.commit()


def fee(p):
    return math.ceil(7 * p * (1 - p) * 100 - 1e-9) / 10000  # dollars per contract


def backfill_strikes(con):
    """The forecast is logged the day before, when Kalshi hasn't listed the strikes yet (the event opens at
    midnight Central). Once the event exists, attach its strikes to the logged forecast, priced from the
    mu/sigma saved at log time, so nothing after the forecast leaks in."""
    rows = con.execute("""SELECT f.id, f.op_day, f.mu, f.sigma FROM grid_forecasts f
                          WHERE NOT EXISTS (SELECT 1 FROM grid_strikes s WHERE s.forecast_id=f.id)
                            AND f.op_day <= ?""", (central_now().date().isoformat(),)).fetchall()
    for fid, op, mu, sg in rows:
        try:
            _, strikes = kalshi_strikes(dt.date.fromisoformat(op))
        except Exception as e:
            print(f"  [warn] grid strikes for {op}: {e}"); continue
        for s in strikes:
            con.execute("INSERT INTO grid_strikes (forecast_id, ticker, strike, model_p) VALUES (?,?,?,?)",
                        (fid, s["ticker"], s["strike"], p_above(mu, sg, s["strike"])))
        print(f"grid {op}: attached {len(strikes)} strikes to the logged forecast")
    con.commit()


def score(write=True):
    con = _con()
    backfill_strikes(con)
    # fill the benchmark price (2 AM Central on the operating day) for settled days that lack it
    rows = con.execute("""SELECT s.rowid, s.ticker, f.op_day FROM grid_strikes s JOIN grid_forecasts f ON f.id=s.forecast_id
                          JOIN grid_settlements g ON g.op_day=f.op_day WHERE s.bench_bid IS NULL AND s.bench_ask IS NULL""").fetchall()
    for rowid, ticker, op in rows:
        d = dt.date.fromisoformat(op)
        offset = 5 if 3 <= d.month <= 11 else 6   # good enough for a 2 AM benchmark
        b, a = kalshi_price_at(ticker, dt.datetime(d.year, d.month, d.day, BENCH_HOUR_CT + offset))
        con.execute("UPDATE grid_strikes SET bench_bid=?, bench_ask=? WHERE rowid=?", (b if b is not None else -1, a if a is not None else -1, rowid))
    con.commit()
    q = con.execute("""SELECT f.op_day, f.mu, f.sigma, s.strike, s.model_p, s.bench_bid, s.bench_ask, g.peak
                       FROM grid_forecasts f JOIN grid_strikes s ON s.forecast_id=f.id JOIN grid_settlements g ON g.op_day=f.op_day
                       WHERE f.id IN (SELECT MIN(id) FROM grid_forecasts GROUP BY op_day) ORDER BY f.op_day, s.strike""").fetchall()
    days, n, bm, bk, nk, trades = set(), 0, 0.0, 0.0, 0, []
    for op, mu, sg, k, p, bb, ba, peak in q:
        y = 1.0 if peak > k else 0.0
        days.add(op); n += 1; bm += (p - y) ** 2
        if bb is not None and ba is not None and 0 <= bb < ba <= 100:
            mid = (bb + ba) / 200; bk += (mid - y) ** 2; nk += 1
            if ba < 100 and p - ba / 100 - fee(ba / 100) > EDGE_MIN:
                trades.append(y - ba / 100 - fee(ba / 100))
            if bb > 0 and bb / 100 - p - fee(bb / 100) > EDGE_MIN:
                trades.append((1 - y) - (1 - bb / 100) - fee(bb / 100))
    lines = ["# Grid desk scorecard: ERCOT daily peak (research, not public)", "",
             f"Operating days scored: {len(days)}; strikes: {n}.", ""]
    if n:
        lines.append(f"- Model Brier (forecast logged the day before, 11 AM ET): {bm / n:.4f}")
    if nk:
        lines.append(f"- Market Brier at {BENCH_HOUR_CT} AM Central on the operating day (mid): {bk / nk:.4f} on {nk} strikes")
    if trades:
        lines.append(f"- Paper trades at the {BENCH_HOUR_CT} AM price with edge > {EDGE_MIN:.2f} after fees: {len(trades)}, "
                     f"average {sum(trades) / len(trades) * 100:+.1f} cents per contract, total {sum(trades):+.2f} dollars per 1-lot")
    text = "\n".join(lines) + "\n"
    print(text)
    if write:
        os.makedirs(REPORTS, exist_ok=True)
        with open(os.path.join(REPORTS, "grid_scorecard.md"), "w") as f:
            f.write(text)
    return text


def daily(dry=False, force=False):
    for step, fn in (("grid settle", settle), ("grid run", lambda: run(dry=dry, force=force)), ("grid score", score)):
        print(f"\n######## {step}")
        try:
            fn()
        except Exception as e:
            print(f"[error] {step}: {e!r}")
