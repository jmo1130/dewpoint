# Rain desk backtest: Kalshi daily rain (KXRAIN)

Settled markets with candles: 3810 across 38 cities, 2026-07-15 to 2026-12-06. Base rate of Yes: 0.250.


## Forecast lag: previous_day2 (stale, all issued before 11 AM ET D-1)

Rows 3667. Median spread 1c.

| Forecast | Brier |
|---|---|
| Climatology (base rate) | 0.1894 |
| Market mid, 11 AM ET D-1 | 0.0734 |
| Model (CV logistic on multi-model QPF) | 0.0810 |
| Market + model blend (CV) | 0.0719 |

Blend weights (full fit) [const, frac wet, log med, log max, logit mid]: [-0.97, 0.66, 0.02, 0.28, 0.98]

| Rule | Trades | Win rate | Avg P&L per contract (after taker fee) | t |
|---|---|---|---|---|
| model, edge>0.03 | 1340 | 0.47 | -0.83c | -0.8 |
| model, edge>0.06 | 980 | 0.48 | +0.06c | 0.1 |
| model, edge>0.10 | 670 | 0.45 | -0.58c | -0.4 |
| blend, edge>0.03 | 583 | 0.75 | +0.74c | 0.4 |
| blend, edge>0.06 | 199 | 0.66 | -3.10c | -1.0 |
| blend, edge>0.10 | 27 | 0.70 | +7.46c | 0.8 |

By city (model minus market Brier; negative = model better):

| City | n | Market | Model | Blend |
|---|---|---|---|---|
| ABQ | 62 | 0.094 | 0.094 | 0.094 |
| ATL | 135 | 0.098 | 0.112 | 0.099 |
| AUS | 134 | 0.067 | 0.064 | 0.063 |
| BOS | 130 | 0.064 | 0.074 | 0.060 |
| CHI | 135 | 0.076 | 0.066 | 0.068 |
| CLE | 14 | 0.050 | 0.057 | 0.052 |
| CLL | 78 | 0.079 | 0.080 | 0.080 |
| CMH | 77 | 0.058 | 0.074 | 0.061 |
| DAL | 136 | 0.049 | 0.048 | 0.045 |
| DC | 134 | 0.091 | 0.122 | 0.097 |
| DEN | 133 | 0.107 | 0.101 | 0.104 |
| DTW | 53 | 0.041 | 0.026 | 0.032 |
| EWR | 99 | 0.053 | 0.058 | 0.048 |
| HOU | 133 | 0.118 | 0.127 | 0.119 |
| IND | 60 | 0.064 | 0.057 | 0.059 |
| LAX | 132 | 0.046 | 0.032 | 0.039 |
| LEX | 79 | 0.047 | 0.059 | 0.048 |
| LV | 133 | 0.045 | 0.054 | 0.046 |
| MIA | 136 | 0.161 | 0.175 | 0.162 |
| MIN | 135 | 0.074 | 0.109 | 0.075 |
| MKE | 77 | 0.060 | 0.077 | 0.060 |
| NOLA | 134 | 0.113 | 0.114 | 0.108 |
| NYC | 133 | 0.081 | 0.087 | 0.076 |
| OKC | 136 | 0.070 | 0.081 | 0.071 |
| ORL | 3 | 0.141 | 0.238 | 0.160 |
| PHIL | 134 | 0.084 | 0.092 | 0.082 |
| PIT | 74 | 0.058 | 0.070 | 0.057 |
| PVD | 77 | 0.023 | 0.045 | 0.023 |
| SAN | 19 | 0.067 | 0.111 | 0.079 |
| SATX | 135 | 0.060 | 0.058 | 0.057 |
| SDF | 22 | 0.025 | 0.025 | 0.015 |
| SEA | 136 | 0.067 | 0.069 | 0.064 |
| SFO | 134 | 0.039 | 0.047 | 0.037 |
| SGF | 63 | 0.046 | 0.045 | 0.044 |
| STL | 57 | 0.064 | 0.062 | 0.066 |
| TPA | 55 | 0.061 | 0.064 | 0.057 |
| TTN | 99 | 0.048 | 0.061 | 0.047 |
| WPB | 51 | 0.133 | 0.202 | 0.149 |

Market calibration (mid bucket -> realized Yes rate, n):

- 0.0-0.1: 0.01 (n=1998), model avg 0.04
- 0.1-0.2: 0.12 (n=276), model avg 0.14
- 0.2-0.3: 0.25 (n=165), model avg 0.20
- 0.3-0.4: 0.35 (n=136), model avg 0.33
- 0.4-0.5: 0.34 (n=211), model avg 0.37
- 0.5-0.6: 0.52 (n=155), model avg 0.53
- 0.6-0.7: 0.62 (n=130), model avg 0.64
- 0.7-0.8: 0.80 (n=123), model avg 0.73
- 0.8-0.9: 0.93 (n=151), model avg 0.78
- 0.9-1.0: 0.98 (n=320), model avg 0.91

## Forecast lag: previous_day1 (mildly optimistic)

Rows 3667. Median spread 1c.

| Forecast | Brier |
|---|---|
| Climatology (base rate) | 0.1894 |
| Market mid, 11 AM ET D-1 | 0.0734 |
| Model (CV logistic on multi-model QPF) | 0.0711 |
| Market + model blend (CV) | 0.0677 |

Blend weights (full fit) [const, frac wet, log med, log max, logit mid]: [-1.65, 1.43, 0.33, 0.26, 0.77]

| Rule | Trades | Win rate | Avg P&L per contract (after taker fee) | t |
|---|---|---|---|---|
| model, edge>0.03 | 1309 | 0.58 | +3.64c | 3.5 |
| model, edge>0.06 | 960 | 0.59 | +5.18c | 4.1 |
| model, edge>0.10 | 645 | 0.60 | +7.68c | 4.6 |
| blend, edge>0.03 | 854 | 0.78 | +6.32c | 4.8 |
| blend, edge>0.06 | 498 | 0.77 | +10.45c | 5.8 |
| blend, edge>0.10 | 243 | 0.78 | +16.22c | 6.1 |

By city (model minus market Brier; negative = model better):

| City | n | Market | Model | Blend |
|---|---|---|---|---|
| ABQ | 62 | 0.094 | 0.088 | 0.087 |
| ATL | 135 | 0.098 | 0.108 | 0.100 |
| AUS | 134 | 0.067 | 0.071 | 0.066 |
| BOS | 130 | 0.064 | 0.053 | 0.053 |
| CHI | 135 | 0.076 | 0.053 | 0.057 |
| CLE | 14 | 0.050 | 0.056 | 0.051 |
| CLL | 78 | 0.079 | 0.071 | 0.075 |
| CMH | 77 | 0.058 | 0.057 | 0.056 |
| DAL | 136 | 0.049 | 0.049 | 0.041 |
| DC | 134 | 0.091 | 0.109 | 0.093 |
| DEN | 133 | 0.107 | 0.096 | 0.097 |
| DTW | 53 | 0.041 | 0.032 | 0.035 |
| EWR | 99 | 0.053 | 0.055 | 0.050 |
| HOU | 133 | 0.118 | 0.116 | 0.114 |
| IND | 60 | 0.064 | 0.080 | 0.069 |
| LAX | 132 | 0.046 | 0.037 | 0.040 |
| LEX | 79 | 0.047 | 0.046 | 0.042 |
| LV | 133 | 0.045 | 0.044 | 0.041 |
| MIA | 136 | 0.161 | 0.152 | 0.151 |
| MIN | 135 | 0.074 | 0.064 | 0.061 |
| MKE | 77 | 0.060 | 0.060 | 0.053 |
| NOLA | 134 | 0.113 | 0.095 | 0.096 |
| NYC | 133 | 0.081 | 0.084 | 0.073 |
| OKC | 136 | 0.070 | 0.068 | 0.067 |
| ORL | 3 | 0.141 | 0.169 | 0.159 |
| PHIL | 134 | 0.084 | 0.087 | 0.078 |
| PIT | 74 | 0.058 | 0.063 | 0.056 |
| PVD | 77 | 0.023 | 0.034 | 0.023 |
| SAN | 19 | 0.067 | 0.083 | 0.067 |
| SATX | 135 | 0.060 | 0.046 | 0.050 |
| SDF | 22 | 0.025 | 0.037 | 0.017 |
| SEA | 136 | 0.067 | 0.061 | 0.061 |
| SFO | 134 | 0.039 | 0.038 | 0.036 |
| SGF | 63 | 0.046 | 0.046 | 0.046 |
| STL | 57 | 0.064 | 0.070 | 0.069 |
| TPA | 55 | 0.061 | 0.053 | 0.050 |
| TTN | 99 | 0.048 | 0.052 | 0.045 |
| WPB | 51 | 0.133 | 0.142 | 0.138 |

Market calibration (mid bucket -> realized Yes rate, n):

- 0.0-0.1: 0.01 (n=1998), model avg 0.04
- 0.1-0.2: 0.12 (n=276), model avg 0.12
- 0.2-0.3: 0.25 (n=165), model avg 0.19
- 0.3-0.4: 0.35 (n=136), model avg 0.33
- 0.4-0.5: 0.34 (n=211), model avg 0.36
- 0.5-0.6: 0.52 (n=155), model avg 0.54
- 0.6-0.7: 0.62 (n=130), model avg 0.65
- 0.7-0.8: 0.80 (n=123), model avg 0.77
- 0.8-0.9: 0.93 (n=151), model avg 0.82
- 0.9-1.0: 0.98 (n=320), model avg 0.93

Sanity: model-analysis precip >= 0.01 in agrees with settlement on 0.89 of 3810 market-days (station/day mapping check).

