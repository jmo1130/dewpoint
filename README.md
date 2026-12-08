# Dewpoint forecast engine

Daily bracket probabilities for Kalshi's daily high and daily low temperature markets, logged against
the market price, settled on the official value, and scored. This is the private
track record that runs for 4 to 6 weeks before launch.

## What it does each day

1. **Settle.** For each completed day it stores the high and low Kalshi resolved on (the
   market's `expiration_value`) and the NWS Daily Climate Report (CLI) values as a
   cross-check. Any disagreement is printed.
2. **Forecast.** For today (lead 0) and tomorrow (lead 1), per city:
   - Open-Meteo deterministic models: NBM, GFS, HRRR, ECMWF IFS, ICON, GEM
   - Open-Meteo ensembles: GFS (31 members) and ECMWF (51 members)
   - The official NWS point forecast (daytime high; overnight low for the morning low)
   - Station observations so far today (the high can't finish below, and the low can't
     finish above, what's already been seen). For a same-day low the morning low is
     usually already in, so the day's low is modelled as the lower of the observed
     morning low and the rest of the day's minimum.

   Each model's max is taken over the climate day, which is midnight to midnight
   **local standard time** (as the CLI uses), not the clock day. The models are blended
   with fixed starting weights, a rolling 30-day bias per city and lead is learned
   once settlements exist, and the spread comes from ensemble spread plus model
   disagreement with a floor. That gives a probability for every integer high (or low), which
   is summed into Kalshi's brackets.
3. **Log vs market.** Kalshi's public API supplies each bracket's bid and ask. The
   mid prices, normalised to sum to 1, are stored next to the model's probabilities.
4. **Score.** The first snapshot of each city, day and lead is scored against the
   settled value: multi-bracket Brier score, log loss, top-bracket hit rate, mean
   absolute error, calibration table (model and market), and a paper P&L that buys
   one contract whenever the model's edge is 5 points or more, net of the taker fee.
   Output goes to `reports/scorecard.md` and `reports/scorecard.json`.

All sources are free and need no API keys.

## Cities

Each city runs both its daily-high series (below) and its daily-low series (`low_series` in
`dewpoint/config.py`, e.g. KXLOWTNYC). Lows settle on the same station and report. The public
site shows highs only; lows build a private track record first.

| Key | Kalshi series | Settles on |
|---|---|---|
| NYC | KXHIGHNY | Central Park (CLINYC) |
| CHI | KXHIGHCHI | Midway (CLIMDW) |
| MIA | KXHIGHMIA | Miami Intl (CLIMIA) |
| AUS | KXHIGHAUS | Austin Bergstrom (CLIAUS) |
| DEN | KXHIGHDEN | Denver Intl (CLIDEN) |
| PHL | KXHIGHPHIL | Philadelphia Intl (CLIPHL) |
| LAX | KXHIGHLAX | Los Angeles Intl (CLILAX) |
| DC | KXHIGHTDC | Reagan National (CLIDCA) |
| BOS | KXHIGHTBOS | Boston Logan (CLIBOS) |
| ATL | KXHIGHTATL | Atlanta Hartsfield (CLIATL) |
| LAS | KXHIGHTLV | Las Vegas Harry Reid (CLILAS) |
| DFW | KXHIGHTDAL | Dallas/Fort Worth (CLIDFW) |
| PHX | KXHIGHTPHX | Phoenix Sky Harbor (CLIPHX) |
| SFO | KXHIGHTSFO | San Francisco Intl (CLISFO) |
| OKC | KXHIGHTOKC | Oklahoma City Will Rogers (CLIOKC) |
| HOU | KXHIGHTHOU | Houston Hobby (CLIHOU) |
| SAT | KXHIGHTSATX | San Antonio Intl (CLISAT) |
| SEA | KXHIGHTSEA | Seattle-Tacoma (CLISEA) |

The 12 added on Nov 30 were picked by Kalshi trading volume. Still not covered: Minneapolis,
Louisville, New Orleans, San Diego, Newark, Trenton and about 25 international cities. Add a city by adding a line to
`CITIES` in `dewpoint/config.py`. `python -m dewpoint discover` prints the live list.

Note: Kalshi's rules now say the value comes "according to The Weather Company"
(weather.com/kalshi) for the named NWS climate station. That's why settlement uses
Kalshi's own resolved value first and keeps the NWS CLI value as a check.

## Setup (Windows)

1. Install Python 3.10 or newer from python.org (tick "Add python.exe to PATH").
2. In this folder: `pip install -r requirements.txt`
3. Try it: `python -m dewpoint run --dry` prints today's and tomorrow's
   probabilities against Kalshi without saving anything.

## Running it daily

Run `run_daily.bat` once a day at **11:00 AM Eastern**. Kalshi opens the next
day's brackets at 10:00 AM ET and settles the previous day by about 8:00 AM ET,
so 11:00 catches both. A consistent snapshot time keeps the track record honest.

Windows Task Scheduler, one line in a Command Prompt (adjust the path):

```
schtasks /Create /SC DAILY /ST 11:00 /TN "Dewpoint daily" /TR "\"%USERPROFILE%\Claude\Projects\dewpoint\run_daily.bat\""
```

The PC has to be on and awake at 11:00. A missed day is just a gap in the record,
but for a public track record a cloud runner (GitHub Actions, free) is sturdier.

## Commands

```
python -m dewpoint daily      settle, forecast, score (what the scheduler runs)
python -m dewpoint run        forecasts vs Kalshi for today and tomorrow
python -m dewpoint settle     store official highs and lows for the last 10 days
python -m dewpoint score      rebuild reports/scorecard.md
python -m dewpoint discover   list Kalshi daily high and low series
  --cities NYC,CHI            limit to some cities
  --dry                       print only, don't save
python tests/smoke_test.py    offline test of the whole pipeline
```

## Files

- `data/dewpoint.db`: SQLite database (`forecasts`, `brackets`, `settlements`). Back this up; it *is* the track record.
- `reports/scorecard.md`: the latest scorecard.
- `logs/`: one log per day from the scheduled job.
- `site/board.json`, `site/scorecard.json`: the website feed, in the format the Dewpoint
  site expects (see dewpoint-site/README.md). The board is tomorrow's forecast from the
  11 AM ET run, and the public scorecard grades exactly those snapshots (lead 1).

## Known limits of v1

- Blend weights and the spread floor are starting guesses. Re-fit them after
  about 3 weeks of settled data (the `components` column keeps every model's value).
- Same-day (lead 0) highs use observations only as a floor. After mid-afternoon
  the high is mostly known and the market will be sharper than the model. Each
  same-day row logs the models' rest-of-day max/min (`rest_extreme`) so a
  rest-of-day model can be backtested once a few weeks have settled.
- `python tools/calib_backtest.py` replays the settled history walk-forward to
  compare bias-correction and spread settings before changing them.
- Paper P&L assumes you fill one contract at the quoted ask with no slippage.
