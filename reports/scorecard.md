# Dewpoint scorecard

Generated 2026-12-01 17:16 UTC. First logged snapshot per city, day and lead, settled on the value Kalshi resolved on (NWS Daily Climate Report via The Weather Company). Market = Kalshi mid price at the time of the snapshot, normalised per event.

| Slice | Days | Brier model | Brier market | Log loss model | Log loss market | Top bracket hit model | Top bracket hit market | Mean abs err (F) | Paper P&L (c) | Trades |
|---|---|---|---|---|---|---|---|---|---|---|
| ALL | 6 | 0.690 | 0.365 | 1.19 | 0.63 | 33% | 67% | 1.1 | -354 | 20 |
| lead 0 | 6 | 0.690 | 0.365 | 1.19 | 0.63 | 33% | 67% | 1.1 | -354 | 20 |
| AUS lead 0 | 1 | 0.583 | 0.102 | 1.03 | 0.29 | 0% | 100% | 0.6 | -23 | 4 |
| CHI lead 0 | 1 | 0.549 | 0.521 | 1.01 | 0.76 | 100% | 0% | 0.3 | -14 | 4 |
| DEN lead 0 | 1 | 0.607 | 0.383 | 0.96 | 0.71 | 0% | 100% | 1.7 | -46 | 4 |
| MIA lead 0 | 1 | 1.194 | 0.447 | 2.07 | 0.72 | 0% | 100% | 2.1 | -107 | 3 |
| NYC lead 0 | 1 | 0.919 | 0.599 | 1.45 | 0.93 | 0% | 0% | 1.4 | -121 | 3 |
| PHL lead 0 | 1 | 0.288 | 0.140 | 0.59 | 0.36 | 100% | 100% | 0.4 | -43 | 2 |

Lower Brier and log loss are better. Paper P&L buys YES (or NO) at the quoted ask when the model's edge is at least 5 points, one contract each, net of Kalshi's taker fee.

## Calibration (bracket level)

| Forecast bin | Model n | Model said | Happened | Market n | Market said | Happened |
|---|---|---|---|---|---|---|
| 0-10% | 17 | 2% | 0% | 23 | 2% | 0% |
| 10-20% | 7 | 15% | 14% | 2 | 17% | 0% |
| 20-30% | 3 | 24% | 33% | 1 | 20% | 0% |
| 30-40% | 5 | 36% | 60% | 2 | 36% | 50% |
| 40-50% | 1 | 46% | 0% | 6 | 47% | 50% |
| 50-60% | 3 | 56% | 33% | 0 |  |  |
| 60-70% | 0 |  |  | 1 | 70% | 100% |
| 70-80% | 0 |  |  | 1 | 74% | 100% |
| 80-90% | 0 |  |  | 0 |  |  |
| 90-100% | 0 |  |  | 0 |  |  |

## Daily log

| Date | City | Lead | Forecast | Actual | P(model) on winner | P(market) on winner | Paper P&L |
|---|---|---|---|---|---|---|---|
| 2026-11-30 | PHL | 0 | 60.4 ± 1.3 | 60 | 55% | 70% | -43 |
| 2026-11-30 | NYC | 0 | 59.4 ± 1.3 | 58 | 23% | 40% | -121 |
| 2026-11-30 | MIA | 0 | 82.9 ± 1.3 | 85 | 13% | 49% | -107 |
| 2026-11-30 | DEN | 0 | 58.3 ± 1.4 | 60 | 38% | 49% | -46 |
| 2026-11-30 | CHI | 0 | 42.3 ± 2.0 | 42 | 36% | 47% | -14 |
| 2026-11-30 | AUS | 0 | 63.4 ± 1.8 | 64 | 36% | 74% | -23 |
