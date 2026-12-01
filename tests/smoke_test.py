"""Offline end-to-end test: fakes every network call and runs run -> settle -> score."""
import datetime as dt, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp()
os.environ["DEWPOINT_DB"] = os.path.join(_tmp, "t.db")
os.environ["DEWPOINT_SITE"] = os.path.join(_tmp, "site")
os.environ["DEWPOINT_REPORTS"] = os.path.join(_tmp, "reports")
from dewpoint import engine, sources as src

def det(c, dates): return {"gfs_seamless": {d: 58.0 for d in dates}, "ncep_nbm_conus": {d: 59.0 for d in dates}}
def ens(c, dates): return {d: [57 + (i % 5) for i in range(40)] for d in dates}
def brackets(series, d):
    rows = [(None, 56, 4), (57, 58, 30), (59, 60, 55), (61, 62, 12), (63, None, 2)]
    return f"{series}-X", [dict(ticker=f"T{i}", label="", lo=lo, hi=hi, status="finalized", result="",
            yes_bid=p - 1, yes_ask=p + 1, last=p, volume=10, expiration_value="59.00") for i, (lo, hi, p) in enumerate(rows)]
src.openmeteo_deterministic, src.openmeteo_ensemble = det, ens
src.nws_forecast_highs = lambda c: {}
src.nws_obs_max_so_far = lambda c, d: (None, 0)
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
assert per["ALL"]["n"] == 2, per
print("ALL:", dict(per["ALL"]))
print("smoke test passed")

# members feed (site/_members/) is written alongside the public feed
import json
mdir = os.path.join(os.environ["DEWPOINT_SITE"], "_members")
desk = json.load(open(os.path.join(mdir, "desk.json"), encoding="utf-8"))
scores = json.load(open(os.path.join(mdir, "scores.json"), encoding="utf-8"))
index = json.load(open(os.path.join(mdir, "archive", "index.json"), encoding="utf-8"))
assert scores["leads"] and scores["log"], scores
assert index["days"] and os.path.exists(os.path.join(mdir, "archive", index["days"][0]["date"] + ".json")), index
print("members feed ok:", len(desk["boards"]), "boards,", len(index["days"]), "archived days")
