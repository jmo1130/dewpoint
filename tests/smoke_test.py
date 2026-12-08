"""Offline end-to-end test: fakes every network call and runs run -> settle -> score."""
import datetime as dt, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp()
os.environ["DEWPOINT_DB"] = os.path.join(_tmp, "t.db")
os.environ["DEWPOINT_SITE"] = os.path.join(_tmp, "site")
os.environ["DEWPOINT_REPORTS"] = os.path.join(_tmp, "reports")
from dewpoint import engine, sources as src

def det(c, dates, rest_from=None, rest_day=None):
    return {"high": {"gfs_seamless": {d: 58.0 for d in dates}, "ncep_nbm_conus": {d: 59.0 for d in dates}},
            "low": {"gfs_seamless": {d: 41.0 for d in dates}, "ncep_nbm_conus": {d: 42.0 for d in dates}}}
def ens(c, dates):
    return {"high": {d: [57 + (i % 5) for i in range(40)] for d in dates},
            "low": {d: [40 + (i % 5) for i in range(40)] for d in dates},
            "paths": {d: [[44 + (i % 5) + 14 * (h > 6 and h < 18) for h in range(24)] for i in range(40)]
                      for d in dates}}
def brackets(series, d):
    if "LOW" in series:
        rows, ev = [(None, 38, 4), (39, 40, 30), (41, 42, 55), (43, 44, 12), (45, None, 2)], "41.00"
    else:
        rows, ev = [(None, 56, 4), (57, 58, 30), (59, 60, 55), (61, 62, 12), (63, None, 2)], "59.00"
    return f"{series}-X", [dict(ticker=f"T{i}", label="", lo=lo, hi=hi, status="finalized", result="",
            yes_bid=p - 1, yes_ask=p + 1, last=p, volume=10, expiration_value=ev) for i, (lo, hi, p) in enumerate(rows)]
src.openmeteo_deterministic, src.openmeteo_ensemble = det, ens
src.nws_forecast = lambda c: {"high": {}, "low": {}}
src.nws_obs_so_far = lambda c, d: (None, None, 0)
src.kalshi_brackets = brackets
src.nws_cli_reports = lambda c: {}
# log forecasts "yesterday" by shifting the clock back one day
real = dt.datetime
class Past(real):
    @classmethod
    def utcnow(cls): return real.utcnow() - dt.timedelta(days=1)
engine.dt.datetime = Past
engine.run(["NYC", "CHI"])
engine.dt.datetime = real
engine.settle()
per, calib, log = engine.score()
assert per["high ALL"]["n"] == 2, per
assert per["low ALL"]["n"] == 2, per
print("high:", dict(per["high ALL"]))
print("low:", dict(per["low ALL"]))

# Learned bias: a shared lean pooled across cities, plus a slower per-city part
from dewpoint.db import connect
con = connect()
day = dt.date(2026, 1, 10)
for i, (city, err) in enumerate([("NYC", 2.0), ("CHI", 3.0), ("MIA", 2.0), ("AUS", 3.0)]):
    con.execute("INSERT INTO forecasts (run_ts, city, kind, target_date, lead, mu_raw) VALUES (?,?,?,?,?,?)",
                ("t", city, "high", (day - dt.timedelta(days=1)).isoformat(), 1, 50.0))
    con.execute("INSERT INTO settlements (city, date, kind, value) VALUES (?,?,?,?)",
                (city, (day - dt.timedelta(days=1)).isoformat(), "high", 50 + err))
con.commit()
b_nyc, b_chi = engine.learned_bias(con, "NYC", "high", 1, day), engine.learned_bias(con, "CHI", "high", 1, day)
assert 1.0 < b_nyc < b_chi < 2.0, (b_nyc, b_chi)               # pooled 10/8 = 1.25, CHI a bit warmer
assert engine.learned_bias(con, "SEA", "high", 1, day) == 1.25  # a city with no history gets the shared lean
assert engine.learned_bias(con, "NYC", "low", 1, day) == 0.0    # lows learn separately
print(f"bias ok: NYC {b_nyc:+.2f}, CHI {b_chi:+.2f}")

# CLI parsing picks up both the maximum and the minimum
from dewpoint.sources import parse_cli
txt = ("...THE CENTRAL PARK NY CLIMATE SUMMARY FOR NOVEMBER 29 2026...\n"
       "  MAXIMUM         58    205 PM  69    1990  49      9       42\n"
       "  MINIMUM         43    706 AM  14    1875  38      5       32\n")
assert parse_cli(txt) == (dt.date(2026, 11, 29), {"high": 58, "low": 43}), parse_cli(txt)
assert parse_cli(txt.replace("SUMMARY FOR NOVEMBER 29 2026...", "SUMMARY FOR NOVEMBER 29 2026...\nVALID AS OF 0700 AM")) is None

# A database from before lows existed upgrades in place
import sqlite3
old = os.path.join(_tmp, "old.db")
c = sqlite3.connect(old)
c.executescript("""CREATE TABLE forecasts (id INTEGER PRIMARY KEY, run_ts TEXT NOT NULL, city TEXT NOT NULL,
  target_date TEXT NOT NULL, lead INTEGER NOT NULL, event_ticker TEXT, mu_raw REAL, bias REAL, mu REAL, sigma REAL,
  obs_max_so_far REAL, n_obs INTEGER, n_models INTEGER, n_ens INTEGER, components TEXT);
  CREATE TABLE settlements (city TEXT NOT NULL, date TEXT NOT NULL, high INTEGER NOT NULL, kalshi_high INTEGER,
  cli_high INTEGER, source TEXT, fetched_ts TEXT, PRIMARY KEY (city, date));
  INSERT INTO settlements VALUES ('NYC','2026-11-29',58,58,58,'Kalshi','x');
  INSERT INTO forecasts (run_ts, city, target_date, lead) VALUES ('t','NYC','2026-11-29',1);""")
c.commit(); c.close()
from dewpoint import db
db.DB_PATH = old
c = db.connect()
assert [tuple(r) for r in c.execute("SELECT city, kind, value, kalshi_value FROM settlements")] == [("NYC", "high", 58, 58)]
assert c.execute("SELECT kind FROM forecasts").fetchone()[0] == "high"

# members feed (site/_members/) is written alongside the public feed
import json
mdir = os.path.join(os.environ["DEWPOINT_SITE"], "_members")
desk = json.load(open(os.path.join(mdir, "desk.json"), encoding="utf-8"))
scores = json.load(open(os.path.join(mdir, "scores.json"), encoding="utf-8"))
index = json.load(open(os.path.join(mdir, "archive", "index.json"), encoding="utf-8"))
assert scores["leads"] and scores["log"], scores
assert index["days"] and os.path.exists(os.path.join(mdir, "archive", index["days"][0]["date"] + ".json")), index
fan = json.load(open(os.path.join(os.environ["DEWPOINT_SITE"], "_members", "fan.json")))
assert set(fan["cities"]) == {"NYC", "CHI"}, fan.keys()
day = next(iter(fan["cities"]["NYC"].values()))
assert len(day["paths"][0]) == 24 and set(day["shift"]) == {"high", "low"}, day.keys()
assert all("sources" in c and "kind" in c for b in desk["boards"] for c in b["cities"])
print("members feed ok:", len(desk["boards"]), "boards,", len(index["days"]), "archived days")
# Same-day low: morning low already in -> mass sits at or just under the observed ceiling
from dewpoint.model import sameday_low_pmf
pm = sameday_low_pmf(50.0, 2.0, 45, {0: 0.25, 1: 0.6, 2: 0.15}, 1.5)
assert abs(sum(pm.values()) - 1) < 1e-9 and max(pm) == 45, pm
assert pm[44] > 0.5 and sum(p for k, p in pm.items() if k < 43) < 0.02, pm
pm = sameday_low_pmf(36.0, 2.0, 45, {0: 0.25, 1: 0.6, 2: 0.15}, 1.5)  # front coming: R governs
assert sum(p for k, p in pm.items() if k <= 42) > 0.95, pm
assert engine._rest_extreme({"a": (60, 40), "b": (62, 42), "c": (61, 44)}, "low") == 42 - 0.6
print("same-day low ok")
print("smoke test passed")
