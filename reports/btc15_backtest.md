# Kalshi 15-minute BTC (KXBTC15M) backtest

Data pulled 2026-12-08T00:46:12.254891Z. 1992 settled markets, 2026-11-17 01:00 to 2026-12-08 00:45 UTC.
Series: BTC 15 min; settlement sources: ['CF Benchmarks']; fee type quadratic x1.

## Volume and liquidity

- Contracts per 15-minute market: median 4,608,344, p10 3,003,274, p90 6,401,841, max 10,790,360.
- Contracts per day: median 414,327,390 (range 76,722,104 to 573,038,620); total over the window 9,345,796,226.
- Busiest hour (ET, median per market): 20:00 at 5,454,923; quietest 6:00 at 2,687,570.
- Share of markets settling Yes (up): 47.6%.
- Quoted spread at minute closes: median 1.0c, mean 0.76c; one cent wide 100% of the time.
- Order book (8 snapshots of the open market): median size at best yes bid 5,659, best no bid 1,502; top 5 levels 15,537 / 6,733 contracts.

## How well free exchange prices track the settlement index

- Coinbase+Bitstamp 1-minute average vs Kalshi's published final value: mean error $-2.25, sd $10.77, median abs $5.03 (n=1992). Target check: sd $10.81.
- The proxy alone gets the up/down result right 98.0% of the time (misses are windows that finished within a few dollars).
- Final move from target: median $96; 15.9% of windows finished within $25.

## Forecast accuracy: model vs market mid (Brier, lower is better)

| Minutes into window | Markets | Market mid | Model | Model better? |
|---|---|---|---|---|
| 1 | 1992 | 0.2329 | 0.2336 | no (t=-0.8) |
| 3 | 1992 | 0.2159 | 0.2166 | no (t=-0.9) |
| 5 | 1992 | 0.1973 | 0.1985 | no (t=-1.4) |
| 8 | 1992 | 0.1527 | 0.1555 | no (t=-3.5) |
| 10 | 1992 | 0.1298 | 0.1317 | no (t=-2.1) |
| 12 | 1992 | 0.0884 | 0.0914 | no (t=-3.3) |
| 13 | 1992 | 0.0663 | 0.0700 | no (t=-4.0) |
| 14 | 1992 | 0.0332 | 0.0365 | no (t=-3.4) |

Blend test (fit on first 60% of time, scored on last 40%): weight on market 1.01, on model 0.00; Brier market 0.1523 vs blend 0.1525 (no improvement).

## Trading simulation (buy at the ask when model edge exceeds fee + threshold; 1 contract)

Taker fee 0.07 x p x (1-p), rounded up to the cent for a 1-contract order and unrounded for large orders. Each market can trade once per checkpoint (minutes 2, 5, 8, 11, 13).

| Latency | Threshold | Trades | Win % | Avg P&L / contract (rounded fee) | Avg P&L (unrounded fee) | t-stat |
|---|---|---|---|---|---|---|
| 0 min | 0c | 6389 | 38% | -1.16c | -0.65c | -1.3 |
| 0 min | 2c | 3809 | 31% | -1.78c | -1.26c | -2.1 |
| 0 min | 5c | 1670 | 25% | -1.74c | -1.22c | -1.4 |
| 0 min | 10c | 331 | 19% | -1.64c | -1.14c | -0.6 |
| 1 min | 0c | 7267 | 34% | -2.55c | -2.04c | -4.4 |
| 1 min | 2c | 6082 | 31% | -2.74c | -2.24c | -4.4 |
| 1 min | 5c | 4683 | 28% | -2.50c | -2.00c | -3.4 |
| 1 min | 10c | 2867 | 24% | -3.10c | -2.59c | -3.5 |

## Calling direction at the open

- Market mid one minute in: Brier 0.2329; a flat 50% scores 0.2500.
- After an up window the next window went up 46.9% (n=949); after a down window 48.3%.
- Following the last hour's direction calls it right 49.5% of the time; the market's favourite one minute in is right 60.1%.

