import json
import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("DEWPOINT_DB", os.path.join(ROOT, "data", "dewpoint.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS forecasts (
  id INTEGER PRIMARY KEY,
  run_ts TEXT NOT NULL,           -- UTC ISO time of the run
  city TEXT NOT NULL,
  target_date TEXT NOT NULL,      -- local (LST) climate day
  lead INTEGER NOT NULL,          -- days ahead in the city's local time (0 = today)
  event_ticker TEXT,
  mu_raw REAL, bias REAL, mu REAL, sigma REAL,
  obs_max_so_far REAL,            -- observed bound so far today: max (high) or min (low)
  n_obs INTEGER,
  n_models INTEGER, n_ens INTEGER,
  components TEXT,                -- JSON {source: forecast value F}
  kind TEXT NOT NULL DEFAULT 'high',  -- 'high' or 'low'
  rest_extreme REAL               -- same-day only: median model max (high) / min (low) over the
                                  -- rest of the day from run time, hourly-adjusted
);
CREATE TABLE IF NOT EXISTS brackets (
  forecast_id INTEGER NOT NULL REFERENCES forecasts(id),
  ticker TEXT NOT NULL, label TEXT, lo INTEGER, hi INTEGER,
  model_p REAL,
  yes_bid REAL, yes_ask REAL, last REAL, volume INTEGER,
  market_p REAL                   -- mid price, normalised so the event sums to 1
);
CREATE TABLE IF NOT EXISTS settlements (
  city TEXT NOT NULL, date TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'high',  -- 'high' or 'low'
  value INTEGER NOT NULL,         -- value used for scoring
  kalshi_value INTEGER,           -- what Kalshi settled on (The Weather Company feed of the CLI)
  cli_value INTEGER,              -- NWS Daily Climate Report, as a cross-check
  source TEXT, fetched_ts TEXT,
  PRIMARY KEY (city, date, kind)
);
"""

INDEXES = """
CREATE INDEX IF NOT EXISTS ix_fc ON forecasts(city, target_date, lead);
CREATE INDEX IF NOT EXISTS ix_fc_kind ON forecasts(city, kind, target_date, lead);
"""


def _migrate(con):
    """Upgrades a database created before daily lows were added (highs only)."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(forecasts)")}
    if "kind" not in cols:
        con.execute("ALTER TABLE forecasts ADD COLUMN kind TEXT NOT NULL DEFAULT 'high'")
    if "rest_extreme" not in cols:
        con.execute("ALTER TABLE forecasts ADD COLUMN rest_extreme REAL")
    cols = {r[1] for r in con.execute("PRAGMA table_info(settlements)")}
    if "kind" not in cols:
        con.executescript("""
          ALTER TABLE settlements RENAME TO settlements_v1;
          CREATE TABLE settlements (
            city TEXT NOT NULL, date TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'high',
            value INTEGER NOT NULL, kalshi_value INTEGER, cli_value INTEGER,
            source TEXT, fetched_ts TEXT, PRIMARY KEY (city, date, kind));
          INSERT INTO settlements (city, date, kind, value, kalshi_value, cli_value, source, fetched_ts)
            SELECT city, date, 'high', high, kalshi_high, cli_high, source, fetched_ts FROM settlements_v1;
          DROP TABLE settlements_v1;
        """)
    con.commit()


def connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    _migrate(con)
    con.executescript(INDEXES)
    return con


def insert_forecast(con, row, brackets):
    cur = con.execute(
        """INSERT INTO forecasts (run_ts, city, kind, target_date, lead, event_ticker, mu_raw, bias,
           mu, sigma, obs_max_so_far, n_obs, n_models, n_ens, components, rest_extreme)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (row["run_ts"], row["city"], row.get("kind", "high"), row["target_date"], row["lead"],
         row.get("event_ticker"), row["mu_raw"], row["bias"], row["mu"], row["sigma"],
         row.get("obs_bound"), row.get("n_obs"), row["n_models"], row["n_ens"],
         json.dumps(row["components"]), row.get("rest_extreme")))
    fid = cur.lastrowid
    for b in brackets:
        con.execute(
            """INSERT INTO brackets (forecast_id, ticker, label, lo, hi, model_p, yes_bid, yes_ask,
               last, volume, market_p) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (fid, b["ticker"], b["label"], b["lo"], b["hi"], b["model_p"], b["yes_bid"],
             b["yes_ask"], b["last"], b.get("volume"), b.get("market_p")))
    con.commit()
    return fid
