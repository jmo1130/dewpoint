"""Rain desk: Kalshi daily rain (KXRAIN, "Will it rain in <city> on <date>?"). Research stage.

The market: Yes if the NWS Daily Climate Report (via The Weather Company) for the station shows
total precipitation strictly above 0.00 in for the local-standard-time day. Trace counts as 0.
38 cities. Each event opens about 10:00 UTC two days ahead and closes early the moment rain is
recorded, so after rain starts there is nothing left to trade.

What this module does each daily run (11 AM ET):
  1. settle: record Yes/No for recent days from Kalshi's finalized markets.
  2. run:    for tomorrow (each city's local date), pull the latest multi-model hourly
             precipitation, turn it into P(rain) with the logistic fit from
             tools/rain_backtest.py, and log it next to the market's bid/ask at that moment.
  3. score:  Brier of the model vs the market price at log time, plus paper trades with an
             edge after the taker fee. Writes reports/rain_scorecard.md.

Nothing here feeds the public site.
"""
import datetime as dt
import json
import math
import os

from . import sources as src
from .config import KALSHI_BASE
from .db import connect, ROOT

SERIES = "KXRAIN"
BACKTEST_BY_CITY = os.path.join(ROOT, "data", "rain", "backtest_by_city.json")
LIVE_MIN_N = 40               # live city-days before a city's edge call counts
REPORTS = os.environ.get("DEWPOINT_REPORTS", os.path.join(ROOT, "reports"))
MODELS = ["gfs_seamless", "ecmwf_ifs025", "icon_seamless", "gem_seamless", "ukmo_seamless"]
WET_IN = 0.01
EDGE_MIN = 0.06

# P(rain) = logistic(W . [1, frac of models wet, log1p(20*median QPF in), log1p(20*max QPF in)])
# Fit by tools/rain_backtest.py on archived runs started by ~10Z D-1 (no look-ahead), 3,667 city-days,
# Jul 15 - Dec 6 2026 (see reports/rain_backtest.md). On its own this LOSES to the 11 AM market
# (Brier 0.078 vs 0.073); the blend with the market price edges it (0.0715) but trades about breakeven.
W = [-3.53, 2.47, 0.80, 0.64]
# Blend: same features plus logit(market mid) as the last term.
WB = [-1.10, 0.74, 0.10, 0.29, 0.93]

# Kalshi city code -> (CLI station, lat, lon, LST offset hours west of UTC, name)
CITIES = {
    "ABQ": ("ABQ", 35.042, -106.616, 7, "Albuquerque"), "ATL": ("ATL", 33.630, -84.442, 5, "Atlanta"),
    "AUS": ("AUS", 30.183, -97.680, 6, "Austin"), "BOS": ("BOS", 42.361, -71.010, 5, "Boston"),
    "CHI": ("ORD", 41.979, -87.905, 6, "Chicago (O'Hare)"), "CLE": ("CLE", 41.405, -81.853, 5, "Cleveland"),
    "CLL": ("CLL", 30.589, -96.364, 6, "College Station"), "CMH": ("CMH", 39.991, -82.877, 5, "Columbus"),
    "DAL": ("DFW", 32.898, -97.019, 6, "Dallas (DFW)"), "DC": ("DCA", 38.848, -77.034, 5, "Washington"),
    "DEN": ("DEN", 39.847, -104.656, 7, "Denver"), "DTW": ("DTW", 42.231, -83.331, 5, "Detroit"),
    "EWR": ("EWR", 40.683, -74.169, 5, "Newark"), "HOU": ("HOU", 29.646, -95.279, 6, "Houston (Hobby)"),
    "IND": ("IND", 39.725, -86.282, 5, "Indianapolis"), "LAX": ("LAX", 33.938, -118.389, 8, "Los Angeles"),
    "LEX": ("LEX", 38.041, -84.606, 5, "Lexington"), "LV": ("LAS", 36.072, -115.163, 8, "Las Vegas"),
    "MIA": ("MIA", 25.788, -80.317, 5, "Miami"), "MIN": ("MSP", 44.883, -93.229, 6, "Minneapolis"),
    "MKE": ("MKE", 42.955, -87.904, 6, "Milwaukee"), "NOLA": ("MSY", 29.993, -90.251, 6, "New Orleans"),
    "NYC": ("NYC", 40.779, -73.969, 5, "New York (Central Park)"), "OKC": ("OKC", 35.389, -97.601, 6, "Oklahoma City"),
    "ORL": ("MCO", 28.418, -81.326, 5, "Orlando"), "PHIL": ("PHL", 39.873, -75.227, 5, "Philadelphia"),
    "PIT": ("PIT", 40.485, -80.214, 5, "Pittsburgh"), "PVD": ("PVD", 41.722, -71.433, 5, "Providence"),
    "SAN": ("SAN", 32.734, -117.183, 8, "San Diego"), "SATX": ("SAT", 29.534, -98.470, 6, "San Antonio"),
    "SDF": ("SDF", 38.177, -85.730, 5, "Louisville"), "SEA": ("SEA", 47.445, -122.314, 8, "Seattle"),
    "SFO": ("SFO", 37.620, -122.365, 8, "San Francisco"), "SGF": ("SGF", 37.240, -93.390, 6, "Springfield MO"),
    "STL": ("STL", 38.753, -90.374, 6, "St. Louis"), "TPA": ("TPA", 27.962, -82.540, 5, "Tampa"),
    "TTN": ("TTN", 40.277, -74.816, 5, "Trenton"), "WPB": ("PBI", 26.683, -80.096, 5, "West Palm Beach"),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS rain_forecasts (
  id INTEGER PRIMARY KEY, run_ts TEXT NOT NULL, city TEXT NOT NULL, target_date TEXT NOT NULL,
  lead INTEGER NOT NULL, ticker TEXT, model_p REAL, frac_wet REAL, qpf_med REAL, qpf_max REAL,
  n_models INTEGER, components TEXT, yes_bid REAL, yes_ask REAL, status TEXT, blend_p REAL);
CREATE TABLE IF NOT EXISTS rain_settlements (
  city TEXT NOT NULL, date TEXT NOT NULL, rained INTEGER NOT NULL, precip_in REAL, source TEXT,
  fetched_ts TEXT, PRIMARY KEY (city, date));
CREATE INDEX IF NOT EXISTS ix_rain_fc ON rain_forecasts(city, target_date, lead);
"""


def _con():
    con = connect()
    con.executescript(SCHEMA)
    return con


def ticker(code, d):
    return f"{src.kalshi_event_ticker(SERIES, d)}-{code}"


def local_date(code, now=None):
    now = now or dt.datetime.utcnow()
    return (now - dt.timedelta(hours=CITIES[code][3])).date()


def prob(frac, med, mx, w=W, mid=None):
    z = w[0] + w[1] * frac + w[2] * math.log1p(20 * med) + w[3] * math.log1p(20 * mx)
    if mid is not None:
        m = min(max(mid, 0.01), 0.99)
        z += w[4] * math.log(m / (1 - m))
    return 1 / (1 + math.exp(-z))


def daily_qpf(times, vals, d, off):
    """Inches over the LST day d. Each hourly value is the hour *ending* at its timestamp."""
    tot, n = 0.0, 0
    for t, v in zip(times, vals):
        if v is None:
            continue
        if (dt.datetime.fromisoformat(t) - dt.timedelta(hours=1 + off)).date() == d:
            tot += v
            n += 1
    return tot if n >= 22 else None


def model_qpf(code, d):
    """{model: inches over target day d} from the latest Open-Meteo runs."""
    _, lat, lon, off, _ = CITIES[code]
    base = dict(latitude=lat, longitude=lon, hourly="precipitation", precipitation_unit="inch",
                timezone="GMT", past_days=1, forecast_days=4)
    out = {}
    try:
        h = src.get_json("https://api.open-meteo.com/v1/forecast", dict(base, models=",".join(MODELS)), tries=2)["hourly"]
        for m in MODELS:
            if f"precipitation_{m}" in h:
                q = daily_qpf(h["time"], h[f"precipitation_{m}"], d, off)
                if q is not None:
                    out[m] = q
    except Exception as e:
        print(f"  [warn] rain {code}: combined model request failed ({e}); trying one by one")
        for m in MODELS:
            try:
                h = src.get_json("https://api.open-meteo.com/v1/forecast", dict(base, models=m), tries=2)["hourly"]
                k = next((k for k in h if k.startswith("precipitation")), None)
                q = daily_qpf(h["time"], h[k], d, off) if k else None
                if q is not None:
                    out[m] = q
            except Exception as e2:
                print(f"  [skip] {m}: {e2}")
    return out


def kalshi_market(code, d):
    try:
        j = src.get_json(f"{KALSHI_BASE}/markets/{ticker(code, d)}", tries=2)
    except Exception:
        return None
    return j.get("market")


# ---------- daily steps ----------

def settle(days_back=7):
    con = _con()
    today = dt.datetime.utcnow().date()
    n_new = 0
    for back in range(1, days_back + 1):
        d = today - dt.timedelta(days=back)
        if con.execute("SELECT COUNT(*) FROM rain_settlements WHERE date=?", (d.isoformat(),)).fetchone()[0] >= len(CITIES):
            continue
        try:
            j = src.get_json(f"{KALSHI_BASE}/markets", params={"event_ticker": src.kalshi_event_ticker(SERIES, d), "limit": 100})
        except Exception as e:
            print(f"  [warn] rain settle {d}: {e}"); continue
        for m in j.get("markets", []):
            code = m["ticker"].rsplit("-", 1)[-1]
            if code not in CITIES or m.get("result") not in ("yes", "no"):
                continue
            ev = m.get("expiration_value")
            try:
                ev = float(ev) if ev not in (None, "") else None
            except ValueError:
                ev = None
            con.execute("INSERT OR REPLACE INTO rain_settlements VALUES (?,?,?,?,?,?)",
                        (code, d.isoformat(), 1 if m["result"] == "yes" else 0, ev, "kalshi", dt.datetime.utcnow().isoformat()))
            n_new += 1
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM rain_settlements").fetchone()[0]
    print(f"rain: {n} city-days settled ({n_new} written this run)")


def run(dry=False, force=False, cities=None):
    """Logs P(rain) for each city's local tomorrow next to the market price right now."""
    con = _con()
    run_ts = dt.datetime.utcnow().isoformat(timespec="seconds") + "Z"
    rows = []
    for code in (cities or CITIES):
        d = local_date(code) + dt.timedelta(days=1)
        if not dry and not force and con.execute(
                "SELECT 1 FROM rain_forecasts WHERE city=? AND target_date=? AND lead=1", (code, d.isoformat())).fetchone():
            continue
        q = model_qpf(code, d)
        if len(q) < 3:
            print(f"  [skip] rain {code} {d}: only {len(q)} models"); continue
        vals = sorted(q.values())
        frac = sum(v >= WET_IN for v in vals) / len(vals)
        med = vals[len(vals) // 2] if len(vals) % 2 else (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2
        p = prob(frac, med, vals[-1])
        m = kalshi_market(code, d) or {}
        b, a = src._cents(m, "yes_bid"), src._cents(m, "yes_ask")
        pb = prob(frac, med, vals[-1], WB, (b + a) / 200) if b is not None and a is not None and a > 0 else None
        rows.append((run_ts, code, d.isoformat(), 1, ticker(code, d), p, frac, med, vals[-1], len(vals),
                     json.dumps({k: round(v, 3) for k, v in q.items()}), b, a, m.get("status"), pb))
        print(f"  rain {code:5s} {d}  model {p * 100:5.1f}%  blend {pb * 100 if pb is not None else float('nan'):5.1f}%  "
              f"market {b}/{a}  wet {frac:.2f}  med {med:.2f} in  max {vals[-1]:.2f} in")
    if dry or not rows:
        return rows
    con.executemany("""INSERT INTO rain_forecasts (run_ts, city, target_date, lead, ticker, model_p, frac_wet, qpf_med,
                       qpf_max, n_models, components, yes_bid, yes_ask, status, blend_p) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
    con.commit()
    return rows


def fee(p):
    return math.ceil(7 * p * (1 - p) * 100 - 1e-9) / 10000  # dollars per contract, rounded up to 0.01c


def _status(bt, lv):
    """Edge call for one city: backtest lead first, then live evidence once there is enough of it."""
    bt_lead = bool(bt and bt["n"] >= 50 and min(bt["model"], bt["blend"]) <= 0.93 * bt["market"])  # 7%+ better
    if lv["nk"] >= LIVE_MIN_N:
        beat = min(lv["bm"], lv["bb"]) / lv["nk"] < lv["bk"] / lv["nk"]
        pnl = sum(lv["trades"])
        if beat and pnl > 0:
            return "EDGE (live)"
        return "no edge live" if not bt_lead else "fading"
    return "watch: backtest lead" if bt_lead else "no edge in backtest"


def _signal(pb, b, a):
    """'yes' / 'no' when the blend beats the price by EDGE_MIN after the taker fee, else None."""
    if pb is None or b is None or a is None or a <= 0:
        return None
    ask, bid = a / 100, b / 100
    if ask < 1 and pb - ask - fee(ask) > EDGE_MIN:
        return "yes"
    if bid > 0 and bid - pb - fee(bid) > EDGE_MIN:
        return "no"
    return None


def _live(con):
    q = con.execute("""SELECT f.city, f.target_date, f.model_p, f.yes_bid, f.yes_ask, s.rained, f.blend_p
                       FROM rain_forecasts f JOIN rain_settlements s ON s.city=f.city AND s.date=f.target_date
                       WHERE f.lead=1 AND f.id IN (SELECT MIN(id) FROM rain_forecasts WHERE lead=1 GROUP BY city, target_date)
                       ORDER BY f.target_date""").fetchall()
    tot = dict(n=0, bm=0.0, nk=0, bk=0.0, bb=0.0, trades=[])
    per = {c: dict(n=0, bm=0.0, nk=0, bk=0.0, bb=0.0, trades=[]) for c in CITIES}
    days = set()
    for city, d, p, b, a, y, pb in q:
        days.add(d)
        for acc in (tot, per.setdefault(city, dict(n=0, bm=0.0, nk=0, bk=0.0, bb=0.0, trades=[]))):
            acc["n"] += 1; acc["bm"] += (p - y) ** 2
            if b is not None and a is not None and 0 <= b <= a <= 100 and a > 0 and pb is not None:
                acc["nk"] += 1; acc["bk"] += ((b + a) / 200 - y) ** 2; acc["bb"] += (pb - y) ** 2
                sig = _signal(pb, b, a)
                if sig == "yes":
                    acc["trades"].append(y - a / 100 - fee(a / 100))
                elif sig == "no":
                    acc["trades"].append(b / 100 - y - fee(b / 100))
    return tot, per, days


def _backtest():
    try:
        return json.load(open(BACKTEST_BY_CITY))
    except Exception:
        return {"cities": {}}


def score(write=True):
    con = _con()
    tot, per, days = _live(con)
    bt = _backtest()
    btc = bt.get("cities", {})
    lines = ["# Rain desk scorecard: Kalshi daily rain (research, not public)", "",
             f"City-days scored live: {tot['n']} over {len(days)} days.", ""]
    if tot["n"]:
        lines.append(f"- Model Brier (logged 11 AM ET the day before): {tot['bm'] / tot['n']:.4f}")
    if tot["nk"]:
        lines.append(f"- Market Brier at the same moment (mid): {tot['bk'] / tot['nk']:.4f} on {tot['nk']} city-days")
        lines.append(f"- Blend (model + market price) Brier: {tot['bb'] / tot['nk']:.4f}")
    if tot["trades"]:
        tr = tot["trades"]
        lines.append(f"- Blend paper trades with edge > {EDGE_MIN:.2f} after the taker fee: {len(tr)}, "
                     f"average {sum(tr) / len(tr) * 100:+.1f} cents per contract, total {sum(tr):+.2f} dollars per 1-lot")
    lines += ["", "## Where we may have an edge, by city", "",
              f"Backtest = {bt.get('source', 'n/a')}, {' to '.join(bt.get('days', []))}. Brier, lower is better. "
              f"Trades = blend vs market with > {EDGE_MIN:.2f} edge after fees, P&L in cents per contract. "
              f"A live call needs {LIVE_MIN_N}+ city-days; one city's backtest lead can be luck (38 cities tested).", "",
              "| City | Status | Backtest n | BT market | BT model | BT blend | BT trades | BT P&L | Live n | Live market | Live model | Live blend | Live trades | Live P&L |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]

    def f4(x):
        return f"{x:.3f}" if x is not None else ""
    rows = []
    for c in CITIES:
        b, lv = btc.get(c), per[c]
        st = _status(b, lv)
        live = [lv["nk"], f4(lv["bk"] / lv["nk"]) if lv["nk"] else "", f4(lv["bm"] / lv["n"]) if lv["n"] else "",
                f4(lv["bb"] / lv["nk"]) if lv["nk"] else "", len(lv["trades"]),
                f"{sum(lv['trades']) / len(lv['trades']) * 100:+.1f}" if lv["trades"] else ""]
        bts = [b["n"], f4(b["market"]), f4(b["model"]), f4(b["blend"]), b["trades"],
               f"{b['pnl_c']:+.1f}" if b.get("pnl_c") is not None else ""] if b else [""] * 6
        gap = (min(b["model"], b["blend"]) - b["market"]) if b else 0
        order = {"EDGE (live)": 0, "watch: backtest lead": 1, "fading": 2}.get(st, 3)
        rows.append((order, gap, f"| {c} ({CITIES[c][4]}) | {st} | " + " | ".join(str(x) for x in bts + live) + " |"))
    lines += [r[2] for r in sorted(rows)]
    text = "\n".join(lines) + "\n"
    print(text)
    if write:
        os.makedirs(REPORTS, exist_ok=True)
        with open(os.path.join(REPORTS, "rain_scorecard.md"), "w") as f:
            f.write(text)
    return text


def export_members(outdir=None):
    """site/_members/rain.json for the members-area rain page (served only through /api/members?f=rain)."""
    outdir = outdir or os.path.join(os.environ.get("DEWPOINT_SITE") or os.path.join(ROOT, "site"), "_members")
    con = _con()
    first = """SELECT f.city, f.target_date, f.run_ts, f.model_p, f.blend_p, f.yes_bid, f.yes_ask, f.frac_wet, s.rained
               FROM rain_forecasts f LEFT JOIN rain_settlements s ON s.city=f.city AND s.date=f.target_date
               WHERE f.lead=1 AND f.target_date=? AND f.id IN
                 (SELECT MIN(id) FROM rain_forecasts WHERE lead=1 GROUP BY city, target_date)"""

    def board(d):
        rows = []
        for city, td, run_ts, p, pb, b, a, wet, y in con.execute(first, (d,)).fetchall():
            if city not in CITIES:
                continue
            mid = (b + a) / 200 if b is not None and a is not None and a > 0 else None
            rows.append(dict(key=city, name=CITIES[city][4], station=CITIES[city][0],
                             bid=b, ask=a, market=mid, dewpoint=pb if pb is not None else p, model=p,
                             agree=wet, signal=_signal(pb, b, a), rained=y, publishedAt=run_ts))
        return rows

    dates = [r[0] for r in con.execute("SELECT DISTINCT target_date FROM rain_forecasts WHERE lead=1 ORDER BY target_date DESC")]
    latest = dates[0] if dates else None
    settled = next((d for d in dates if con.execute(
        "SELECT 1 FROM rain_settlements WHERE date=?", (d,)).fetchone()), None)
    tot, per, days = _live(con)
    bt = _backtest()
    cities = []
    for c in CITIES:
        b, lv = bt.get("cities", {}).get(c), per[c]
        cities.append(dict(
            key=c, name=CITIES[c][4], status=_status(b, lv),
            backtest=dict(days=b["n"], market=b["market"], model=b["model"], blend=b["blend"],
                          skill=round(1 - min(b["model"], b["blend"]) / b["market"], 4) if b["market"] else None,
                          trades=b["trades"], pnlCents=b.get("pnl_c")) if b else None,
            live=dict(days=lv["nk"], market=round(lv["bk"] / lv["nk"], 4) if lv["nk"] else None,
                      dewpoint=round(lv["bb"] / lv["nk"], 4) if lv["nk"] else None,
                      trades=len(lv["trades"]),
                      pnlCents=round(sum(lv["trades"]) / len(lv["trades"]) * 100, 2) if lv["trades"] else None)))
    out = dict(
        generated=dt.datetime.utcnow().isoformat(timespec="seconds") + "Z",
        edgeMin=EDGE_MIN, liveMinDays=LIVE_MIN_N,
        board=dict(targetDate=latest, cities=board(latest)) if latest else None,
        results=dict(targetDate=settled, cities=board(settled)) if settled and settled != latest else None,
        summary=dict(liveDays=len(days), liveCityDays=tot["nk"],
                     market=round(tot["bk"] / tot["nk"], 4) if tot["nk"] else None,
                     dewpoint=round(tot["bb"] / tot["nk"], 4) if tot["nk"] else None,
                     trades=len(tot["trades"]),
                     pnlCents=round(sum(tot["trades"]) / len(tot["trades"]) * 100, 2) if tot["trades"] else None,
                     backtestDays=bt.get("days")),
        cities=cities)
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "rain.json"), "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print(f"rain: members feed written ({len(out['board']['cities']) if out['board'] else 0} cities on the board)")
    return out


def daily(dry=False, force=False):
    steps = (("rain settle", settle), ("rain run", lambda: run(dry=dry, force=force)), ("rain score", score))
    if not dry:
        steps += (("rain members feed", export_members),)
    for step, fn in steps:
        print(f"\n######## {step}")
        try:
            fn()
        except Exception as e:
            print(f"[error] {step}: {e!r}")
