# Gas desk: research (Kalshi AAA gas price markets)

Research only. Nothing here runs in the daily Dewpoint job or touches the public site.

## How the markets settle

* **Underlying:** AAA's average price of regular gas (national, or a state) on the named date, as
  shown on gasprices.aaa.com ("Current Avg."). Kalshi records it to 4 decimals (e.g. 3.4961).
  Source agency is AAA; revisions after expiration are ignored; if AAA posts nothing, the last
  available day's value is used.
* **Daily national (KXAAAGASD) and state (KXAAAGASD{ST}):** ~17 "strictly greater than $X" strikes,
  0.5 cent apart. The market for date D opens 8 AM ET on D-1 and closes 11:59 PM ET on D-1; it
  settles about 10 AM ET on D. AAA's value for D-1 is already public when the market opens, so the
  contract is a bet on one day's change in the AAA average. 0.3 to 1.4M contracts a day nationally;
  states 15 to 30k a day.
* **Weekly (KXAAAGASW):** the AAA value on a Monday; opens the Monday before; strikes 2 cents apart;
  1 to 3M contracts a week.
* **Monthly (KXAAAGASM):** the AAA value on the last day of the month; strikes 5 cents apart.
* Also listed: county-level (KXAAAGASCD*), yearly max/min, a NJ weekly, diesel-free.

## Data (`fetch_history.py`, run by `.github/workflows/gas-research.yml` on push)

Kalshi settled markets + hourly candles (national daily, weekly, monthly; CA, FL, TX, NY daily),
Yahoo RBOB/WTI/Brent/ULSD futures (daily 10y, hourly 2y), EIA weekly US retail (1990-) and Gulf Coast
spot gasoline (1986-), today's AAA national/state page. FRED timed out from Actions; EIA's RBOB spot
files 404 (Gulf conventional spot is used instead). The AAA daily history comes from Kalshi's own
settlement values: 252 consecutive days, 2026-03-26 to 2026-12-02.

## Models (`research/`)

* `model.py` (daily): next-day change in cents = recent AAA changes + lagged RBOB changes (1, 2-4,
  5-10, 11-20 days) + retail-wholesale gap + day of week; Student-t errors scaled by day of week and
  recent error. Walk-forward, refit every day.
* `horizon.py` (weekly/monthly): H-week change regression trained on EIA weekly retail and Gulf spot
  2005-2025, applied to AAA daily values; spread scaled by recent realised error.
* `backtest_states.py`: walk-forward AR(1) on each state's daily change.
* Backtests take the market's bid/ask from the hourly candle at a fixed ET hour of the prior day,
  buy only when the model beats the ask by 5 cents after Kalshi's fee, and score Brier per event.

## Results (Sep to Dec 2026 where candles exist)

| Market | Test | Model | Market |
|---|---|---|---|
| National daily, 68 days | MAE of implied value, cents (9 AM / noon / 4 PM / 11 PM ET) | 0.69 | 0.42 / 0.28 / 0.18 / 0.14 |
| National daily | Brier per day (9 AM / 11 PM) | 0.99 | 0.63 / 0.10 |
| National daily | Trading at the ask | loses 2 to 5 cents a contract at every hour | |
| Weekly, 10 weeks | Brier per week, 6 days out / 1 day out | 1.84 / 0.76 | 0.84 / 0.10 |
| Monthly | 3 months with candles | too few to judge | |
| States (CA FL TX NY), 30-42 days each | Brier at 9 AM ET | better than the mid in all 4 | |
| States | Trading at 9 AM / 10 AM / noon | +1% ROI (239 trades) / -23% / -40% | |

**Verdict: no edge from public wholesale data.** The national market already knows more than
yesterday's AAA plus futures one hour after it opens, and by the close it is within about 0.14 cents.
Traders are almost certainly watching intraday pump prices (GasBuddy's live average, OPIS feeds).
RBOB adds a little information at 9 AM (logistic weight 0.24 next to the market's 0.97) and none by
4 PM. The only soft spot is the state markets right after the 8 AM open, where quotes are stale,
but spreads and fees eat it, and they trade only 15 to 30k contracts a day.

An edge would need a same-day retail price feed. Next test if wanted: log a live retail
average every few hours for 3-4 weeks and check whether it beats the market's 4 PM price.

## Run

    pip install pandas numpy scipy scikit-learn xlrd
    cd gas/research
    python backtest.py          # national daily
    python backtest_wm.py       # weekly + monthly
    python backtest_states.py   # CA FL TX NY
