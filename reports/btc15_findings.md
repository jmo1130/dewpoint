# Kalshi 15-minute Bitcoin markets: should Dewpoint cover them? (Dec 7, 2026)

**Bottom line: no.** It is the deepest market on Kalshi, but the price is very hard to beat. A simple fair-value model, given zero delay, lost to the market at every minute of the window and lost money after fees. Purple Salmon's own scorecard shows the same thing for their BTC models. This is research only. Nothing traded.

## How the market works
- Series `KXBTC15M`, "BTC price up in next 15 mins?". There is a new market every quarter hour, 96 a day, around the clock.
- **Yes** pays $1 if the average of the 60 one-second CF Benchmarks BRTI prints in the last minute is at least the target. The target is the same 60-second average taken just before the window opened. Ties go to Yes.
- The market settles about 4 seconds after the close. Prices tick in 1c steps from 10c to 90c and in 0.1c steps near 0 and 100. Fractional contracts are allowed.
- Fees use Kalshi's standard quadratic taker fee, 0.07 × p × (1−p), so about 1.75c per contract at 50c. Resting (maker) orders pay nothing on this series.

## Volume and liquidity (Nov 17 to Dec 7, 1,992 markets)
- The median market trades **4.6 million contracts**. The 10th to 90th percentile range is 3.0M to 6.4M.
- That adds up to about **414 million contracts a day**, over 1,000 times our temperature markets (KXHIGHNY trades 80k to 300k a day).
- The book is one cent wide essentially all the time. There are thousands of contracts at the best price.
- The busiest hour is 8 PM ET and the quietest is 6 AM ET.

## What Purple Salmon publishes (members area, read-only, Dec 7)
- The research archive shows a **"Crypto 83.55%"** success rate. That archive has not been updated since July 2026.
- The scorecard includes "BTC flagged calls" and "BTC every market", graded on each market's first reading against Kalshi's result. Both tiles were empty today.
- Their cards use a "fixed six-factor formula". A "learned model" is retrained nightly (now version 46). They score both against the market price with Brier:
  - **Last 7 days (128 markets):** formula 0.258, learned 0.245, **market 0.225**. Their direction calls were right 52% and 54% of the time.
  - **Last 30 days (282 markets):** formula 0.240, learned 0.233, **market 0.213**. Their direction calls were right 58% and 57% of the time.
- By their own numbers, the market price beats both of their BTC models. Their 7-day formula scores worse than a coin flip (0.25). I saw no live BTC cards on the board today.

## Our backtest
Method: the "fair value" is a random walk using last-hour realized volatility, priced off a Coinbase + Bitstamp 1-minute average as a stand-in for the BRTI. That stand-in matched Kalshi's published final value within $5 (median) and got the up/down result right 98% of the time. Each forecast was compared with the Kalshi bid and ask at the same minute close.

| Minutes into window | Market Brier | Model Brier |
|---|---|---|
| 1 | 0.2329 | 0.2336 |
| 5 | 0.1973 | 0.1985 |
| 8 | 0.1527 | 0.1555 |
| 13 | 0.0663 | 0.0700 |

- The market is better at every checkpoint. When the two are blended out of sample, the fit puts all the weight on the market and none on the model.
- **Trading at the ask when the model sees an edge after fees:**
  - With zero delay: −0.65c to −1.8c per contract.
  - With a realistic 1-minute delay: −2.0c to −3.1c per contract.
  - Both are losses, and the delayed result is statistically clear (t ≈ −4).
- **Calling direction at the open:** the windows show no momentum or mean reversion. After an up window, the next one went up 46.9%, against 48.3% after a down window. Following the last hour's trend was right 49.5% of the time.
- The price after the first minute already scores 0.233. That is about where Purple Salmon's learned model lands, and their model does not beat the market.

## Why the edge isn't there
- The price is set by bots reading the same index the market settles on, second by second.
- For a model like ours, 1-minute data is already stale.
- The 1.75c fee at 50c is larger than any honest edge in our tests.
- The only plausible angle is fast market making with a direct BRTI feed. Even there, public write-ups report losses to adverse selection. It would be a trading operation, not a newsletter.
- A research newsletter can't deliver a useful 15-minute call: by the time a subscriber reads it, the window has moved.

## What it means for Dewpoint
- Stay out of BTC 15-minute markets as a product.
- The honest marketing point: Purple Salmon promotes crypto accuracy, but their own scorecard shows the market price beating both of their BTC models.
- Daily weather is still where a slower, careful forecaster has a chance. Per the track-record note, that edge isn't proven yet either.

Data and code: `tools/btc15_pull.py`, run by the GitHub Actions workflow `btc15-pull.yml`, and `tools/btc15_backtest.py`. Full output is in `reports/btc15_backtest.md`.
