# Grid desk backtest: ERCOT daily peak vs Kalshi KXTXERCOTPEAKD

Research only. Not for public pages.

## ERCOT's own day-ahead peak forecast (published 09:30 Central the day before)

1054 operating days, 2024-01-02 to 2026-12-01: mean error (actual minus forecast) -354 MW, mean absolute error 1,399 MW (2.1%), standard deviation 1,916 MW.

Kalshi's settled value equals the ERCOT actual peak in this file on 95 of 95 days.

## Model vs market

Market history: 2026-08-28 to 2026-12-01, 97 operating days, 2,022,182 contracts. The market opens at midnight Central on the operating day.

Brier is per strike against the bid/ask mid at that hour; paper trades take the ask (or hit the bid) when the model is more than 10 cents away after Kalshi's fee, one contract each.

| Model | Market hour (Central) | Days | Strikes | Model Brier | Market Brier | Trades | Avg P&L (cents) | Total ($/1-lot) | t |
|---|---|---|---|---|---|---|---|---|---|
| Day-ahead (ERCOT forecast + spread) | 1:00 | 67 | 1255 | 0.0762 | 0.1064 | 97 | -1.8 | -1.78 | -0.4 |
| Day-ahead (ERCOT forecast + spread) | 2:00 | 67 | 1271 | 0.0762 | 0.0771 | 137 | -1.1 | -1.44 | -0.3 |
| Day-ahead (ERCOT forecast + spread) | 4:00 | 67 | 1271 | 0.0762 | 0.0885 | 132 | -3.2 | -4.22 | -1.0 |
| Intraday nowcast | 4:00 | 67 | 1271 | 0.0735 | 0.0885 | 120 | -0.5 | -0.62 | -0.2 |
| Day-ahead (ERCOT forecast + spread) | 6:00 | 67 | 1271 | 0.0762 | 0.0685 | 165 | -5.9 | -9.70 | -2.1 |
| Intraday nowcast | 6:00 | 67 | 1271 | 0.0730 | 0.0685 | 160 | -6.1 | -9.70 | -2.2 |
| Day-ahead (ERCOT forecast + spread) | 9:00 | 67 | 1273 | 0.0761 | 0.0604 | 168 | -10.4 | -17.50 | -4.1 |
| Intraday nowcast | 9:00 | 67 | 1273 | 0.0703 | 0.0604 | 149 | -10.3 | -15.30 | -3.7 |
| Day-ahead (ERCOT forecast + spread) | 12:00 | 67 | 1273 | 0.0761 | 0.0788 | 134 | -7.2 | -9.69 | -2.5 |
| Intraday nowcast | 12:00 | 67 | 1273 | 0.0642 | 0.0788 | 97 | -4.9 | -4.77 | -1.3 |
| Day-ahead (ERCOT forecast + spread) | 15:00 | 67 | 1287 | 0.0808 | 0.0736 | 196 | -10.0 | -19.51 | -6.3 |
| Intraday nowcast | 15:00 | 67 | 1287 | 0.0501 | 0.0736 | 74 | -11.4 | -8.41 | -3.3 |

## Calibration at 2 AM Central (day-ahead model)

Strikes grouped by distance from ERCOT's forecast peak, in model standard deviations (z = (strike - forecast) / sigma).
The model's probabilities match what happened; the market's mid is pulled toward 50% because the far strikes quote wide.

| z | Strikes | Market mid | Model | Settled yes |
|---|---|---|---|---|
| below -2 | 174 | 0.940 | 0.992 | 0.989 |
| -2 to -1 | 190 | 0.871 | 0.925 | 0.958 |
| -1 to -0.5 | 97 | 0.733 | 0.773 | 0.794 |
| -0.5 to 0 | 94 | 0.562 | 0.600 | 0.638 |
| 0 to 0.5 | 105 | 0.378 | 0.403 | 0.419 |
| 0.5 to 1 | 92 | 0.229 | 0.228 | 0.152 |
| 1 to 2 | 202 | 0.124 | 0.076 | 0.059 |
| above 2 | 317 | 0.081 | 0.005 | 0.006 |

## Read

- ERCOT's day-ahead peak forecast is hard to improve on. A learned bias (load level, season, recent errors) and Texas
  temperature forecasts cut its mean absolute error by about 2% over 2024 to 2026, and made it worse in the Aug to Dec 2026
  market window. Even perfect knowledge of the next day's temperature error at nine Texas points barely helps: the
  correlation of ERCOT's peak error with the temperature forecast error is 0.10.
- At the open (1 to 2 AM Central) the market prices about where ERCOT's forecast plus an honest spread does. The model is
  better calibrated than the mid, but the spread (median 10 to 21 cents) and the fee eat the difference: crossing the
  spread loses 1 to 2 cents a contract, statistically zero.
- From 6 AM on, the market knows more than this model can (ERCOT's newer forecasts and five-minute real-time load), and
  taking its prices loses 5 to 11 cents a contract.
- Volume: 2.0M contracts lifetime, almost all Aug 28 to Oct 31 2026; November ran from 0 to 7,500 a day.
- So there is no demonstrated edge yet. The two things worth testing forward: (1) running at midnight Central with ERCOT's
  latest hourly forecast vintage, which the history here does not have (only the 09:30 vintage the day before), and
  (2) quoting resting orders at model fair value at the open instead of crossing the spread. The daily run now logs
  tomorrow's ladder so the forward record starts accumulating.
