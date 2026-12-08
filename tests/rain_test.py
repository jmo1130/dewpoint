"""Offline test of the rain desk: fakes Open-Meteo and Kalshi, runs settle -> run -> score."""
import datetime as dt, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp()
os.environ["DEWPOINT_DB"] = os.path.join(_tmp, "t.db")
os.environ["DEWPOINT_REPORTS"] = os.path.join(_tmp, "reports")
from dewpoint import rain

assert rain.ticker("NYC", dt.date(2026, 12, 6)) == "KXRAIN-26DEC06-NYC"
# daily_qpf: hour-ending values, LST day for Eastern (UTC-5) = 06Z..05Z next day labels
t0 = dt.datetime(2026, 12, 6, 0)
times = [(t0 + dt.timedelta(hours=h)).isoformat() for h in range(48)]
vals = [0.01] * 48
assert abs(rain.daily_qpf(times, vals, dt.date(2026, 12, 6), 5) - 0.24) < 1e-9
assert rain.prob(0, 0, 0) < 0.1 and rain.prob(1, 0.5, 1.0) > 0.9

rain.model_qpf = lambda code, d: {m: (0.2 if code == "SEA" else 0.0) for m in rain.MODELS}
rain.kalshi_market = lambda code, d: dict(yes_bid_dollars="0.40", yes_ask_dollars="0.42", status="active")
rows = rain.run(cities=["SEA", "LAX"])
assert len(rows) == 2 and rows[0][5] > 0.7 and rows[0][14] is not None and rows[1][5] < 0.1, rows
assert rain.run(cities=["SEA", "LAX"]) == []  # no double logging
con = rain._con()
for code, y in (("SEA", 1), ("LAX", 0)):
    d = rows[0][2]
    con.execute("INSERT INTO rain_settlements VALUES (?,?,?,?,?,?)", (code, d, y, None, "kalshi", ""))
con.commit()
txt = rain.score()
assert "City-days scored live: 2" in txt and "paper trades" in txt and "| CHI " in txt, txt
print("rain test OK")

# members feed
out = rain.export_members(os.path.join(_tmp, "_members"))
assert out["board"]["cities"] and out["results"] is None and len(out["cities"]) == len(rain.CITIES), out
assert os.path.exists(os.path.join(_tmp, "_members", "rain.json"))
print("rain members feed OK")
