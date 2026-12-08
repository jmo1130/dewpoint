# Market scan, Dec 7 2026: what else could Dewpoint cover?

Research only. Volumes are lifetime contracts per Kalshi series (`/series?include_volume=true`), pulled Dec 7.
Already evaluated and skipped earlier: Polymarket temperatures (open), ERCOT peak (no edge yet),
AAA gas (no edge from wholesale data), 15-minute BTC (market wins).

## Ranked candidates

| # | Market | Volume | Settlement | Fits a daily newsletter? | Edge plausibility | Verdict |
|---|---|---|---|---|---|---|
| 1 | Kalshi daily rain, KXRAIN (38 cities, "rain > 0.00 in today?") + KXRAINNYC | 110M + 31M since Jul 14 (~0.8M/day) | NWS CLI via The Weather Company; trace = 0; closes early once rain is recorded | Yes: same stations and pipeline as our highs | Tested below: market is well calibrated; public models don't beat it | Log privately, don't sell yet |
| 2 | Kalshi hourly directional temps (KXTEMPMIAH, NYC, LA, CHI, AUS, DC) | ~110M combined | Synoptic Data reading at the top of the hour | No: each market lives 1 hour; it's a bot/speed game | Possible from 1-5 min station obs, but that's an intraday trading edge, not research | Skip for the newsletter |
| 3 | Spotify daily US chart (KXSPOTIFYD), Netflix weekly top 10 (KXNETFLIXRANK*) | 22M; 18M + 12M | Spotify Charts; Netflix Tudum weekly list | Yes, but off-brand (not weather) | Real information routes exist (daily stream trackers, daily Netflix rank trackers before the Tuesday list) | Best non-weather idea; separate product if ever |
| 4 | Econ releases: jobless claims (KXJOBLESSCLAIMS 1.9M), CPI, payrolls, TSA weekly (6.5M) | thin to huge | Official releases | Weekly/monthly | Crowded; public nowcasts | Skip |
| 5 | Commodities 15-min/daily (gold, WTI, natgas) | huge | Price feeds | No | Same as BTC15: market wins | Skip |
| 6 | Snow/rain monthly, hurricanes, tornado counts; Polymarket non-temp weather | <10M each; Polymarket precip <$10k | Various | Seasonal | Thin | Skip |

Polymarket's weather tag is ~97% temperature markets; rain/precip events there trade under $10k.

## Rain backtest (the top candidate)

3,810 settled KXRAIN markets, 38 cities, Jul 15 to Dec 6 2026. Market price = hourly candle at
11 AM ET the day before. Forecast = five global models (GFS/HRRR, ECMWF, ICON, GEM, UKMO) from
Open-Meteo's archive, turned into P(rain) by a cross-validated logistic fit. Full detail:
`reports/rain_backtest.md`.

| Forecast available at 11 AM ET | Brier (lower is better) |
|---|---|
| Climatology | 0.189 |
| Kalshi market mid | **0.073** |
| Our model, runs published before 11 AM ET | 0.078 |
| Our model blended with the market price | 0.0715 |
| (Our model using later runs: look-ahead, not real) | 0.070 |

- Trading the blend at 11 AM with > 6c edge after fees: 272 trades, +0.6c per contract (t = 0.2). Breakeven.
- Same test for a 3 PM ET edition (12Z runs in): +1.8c (t = 0.7). A 6 PM CT edition: +4.6c on 217 trades (t = 1.6). Not significant.
- The market is well calibrated in every 10% bucket. A first pass that looked like +5c/contract used model
  runs issued after 11 AM; with only runs available at publish time the edge disappears.
- Same lesson as ERCOT and gas: the market already prices the public models. An edge in rain would
  need fresher information (radar and live station data on the day), which is an intraday trading game.

## What's in the repo

- `dewpoint/rain.py`, `python -m dewpoint rain`: logs model and blend P(rain) for all 38 cities at the 11 AM run,
  the market bid/ask at that moment, settles from Kalshi, writes `reports/rain_scorecard.md`. Private, nothing on the site.
- `tools/rain_pull.py` (GitHub Actions: "Rain desk history pull") and `tools/rain_backtest.py`.
