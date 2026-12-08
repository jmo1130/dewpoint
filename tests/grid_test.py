"""Offline test of the grid desk: fakes ERCOT and Kalshi, runs settle -> run -> score."""
import datetime as dt, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp()
os.environ["DEWPOINT_DB"] = os.path.join(_tmp, "t.db")
os.environ["DEWPOINT_REPORTS"] = os.path.join(_tmp, "reports")
from dewpoint import grid

today = grid.central_now().date()
def hours(base, act=True):
    return {he: dict(cur=base + 300 * min(he, 18), da=base + 300 * min(he, 18), act=(base + 300 * min(he, 18) + 500) if act else None)
            for he in range(1, 25)}
grid.ercot_dashboard = lambda: {
    "previousDay": dict(day=(today - dt.timedelta(days=1)).isoformat(), hours=hours(50000)),
    "currentDay": dict(day=today.isoformat(), hours=hours(50000)),
    "nextDay": dict(day=(today + dt.timedelta(days=1)).isoformat(), hours=hours(51000, act=False))}
def strikes(op_day):
    return grid.event_ticker(op_day), [dict(ticker=f"T{k}", strike=float(k), yes_bid=40.0, yes_ask=45.0, status="active",
                                            result="", expiration_value="55,900.00 MW") for k in range(53000, 60000, 1000)]
grid.kalshi_strikes = strikes
grid.kalshi_price_at = lambda t, w: (30.0, 35.0)
grid.ercot_actual_peak = lambda d: None

assert grid.event_ticker(dt.date(2026, 12, 2)) == "KXTXERCOTPEAKD-26DEC03"
grid.settle()
grid.run()
grid.run()  # second run the same day must not log twice
con = grid._con()
assert con.execute("SELECT COUNT(*) FROM grid_forecasts").fetchone()[0] == 1
f = con.execute("SELECT fc_peak, sigma FROM grid_forecasts").fetchone()
assert abs(f[0] - (51000 + 300 * 18)) < 1e-6 and 500 < f[1] < 3000, f
# pretend tomorrow settled, then score
con.execute("INSERT INTO grid_settlements VALUES (?,?,?,?,?,?)", ((today + dt.timedelta(days=1)).isoformat(), 56500, 56500, None, "kalshi", ""))
con.commit()
txt = grid.score()
assert "strikes: 7" in txt, txt
print("grid test OK")

# Forecast logged before Kalshi listed the event: strikes are attached later, priced from the logged mu/sigma.
past = (today - dt.timedelta(days=1)).isoformat()
cur = con.execute("INSERT INTO grid_forecasts (run_ts, op_day, lead, event_ticker, fc_peak, fc_peak_he, mu, sigma, source)"
                  " VALUES ('x', ?, 1, 'E', 56000, 17, 56000, 1300, 'test')", (past,))
fid = cur.lastrowid
con.execute("INSERT OR REPLACE INTO grid_settlements (op_day, peak) VALUES (?, 56500)", (past,))
con.commit()
grid.score()
got = con.execute("SELECT strike, model_p, bench_bid FROM grid_strikes WHERE forecast_id=? ORDER BY strike", (fid,)).fetchall()
assert len(got) == 7 and abs(got[3][1] - grid.p_above(56000, 1300, 56000)) < 1e-9 and got[0][2] == 30.0, got
grid.score()  # idempotent
assert con.execute("SELECT COUNT(*) FROM grid_strikes WHERE forecast_id=?", (fid,)).fetchone()[0] == 7
print("backfill ok")
