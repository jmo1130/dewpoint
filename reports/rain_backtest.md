# Rain desk backtest: Kalshi daily rain (KXRAIN)

Settled markets with candles: 3810 across 38 cities, 2026-07-15 to 2026-12-06. Base rate of Yes: 0.250.


## Forecasts: CLEAN hybrid (every value from runs started by ~10Z D-1, published before 11 AM ET)

Rows 3667. Median spread 1c.

| Forecast | Brier |
|---|---|
| Climatology (base rate) | 0.1894 |
| Market mid, 11 AM ET D-1 | 0.0734 |
| Model (CV logistic on multi-model QPF) | 0.0782 |
| Market + model blend (CV) | 0.0715 |

Blend weights (full fit) [const, frac wet, log med, log max, logit mid]: [-1.1, 0.74, 0.1, 0.29, 0.93]

| Rule | Trades | Win rate | Avg P&L per contract (after taker fee) | t |
|---|---|---|---|---|
| model, edge>0.03 | 1297 | 0.51 | +0.14c | 0.1 |
| model, edge>0.06 | 947 | 0.51 | +0.15c | 0.1 |
| model, edge>0.10 | 658 | 0.49 | +0.10c | 0.1 |
| blend, edge>0.03 | 652 | 0.74 | -0.22c | -0.1 |
| blend, edge>0.06 | 272 | 0.70 | +0.64c | 0.2 |
| blend, edge>0.10 | 46 | 0.74 | +10.42c | 1.6 |

By city (model minus market Brier; negative = model better):

| City | n | Market | Model | Blend |
|---|---|---|---|---|
| ABQ | 62 | 0.094 | 0.096 | 0.093 |
| ATL | 135 | 0.098 | 0.119 | 0.101 |
| AUS | 134 | 0.067 | 0.068 | 0.064 |
| BOS | 130 | 0.064 | 0.071 | 0.060 |
| CHI | 135 | 0.076 | 0.061 | 0.065 |
| CLE | 14 | 0.050 | 0.064 | 0.053 |
| CLL | 78 | 0.079 | 0.068 | 0.077 |
| CMH | 77 | 0.058 | 0.064 | 0.059 |
| DAL | 136 | 0.049 | 0.047 | 0.044 |
| DC | 134 | 0.091 | 0.118 | 0.095 |
| DEN | 133 | 0.107 | 0.099 | 0.102 |
| DTW | 53 | 0.041 | 0.029 | 0.032 |
| EWR | 99 | 0.053 | 0.044 | 0.045 |
| HOU | 133 | 0.118 | 0.122 | 0.118 |
| IND | 60 | 0.064 | 0.061 | 0.061 |
| LAX | 132 | 0.046 | 0.032 | 0.039 |
| LEX | 79 | 0.047 | 0.052 | 0.047 |
| LV | 133 | 0.045 | 0.051 | 0.046 |
| MIA | 136 | 0.161 | 0.164 | 0.159 |
| MIN | 135 | 0.074 | 0.107 | 0.077 |
| MKE | 77 | 0.060 | 0.072 | 0.060 |
| NOLA | 134 | 0.113 | 0.113 | 0.108 |
| NYC | 133 | 0.081 | 0.080 | 0.075 |
| OKC | 136 | 0.070 | 0.079 | 0.071 |
| ORL | 3 | 0.141 | 0.201 | 0.160 |
| PHIL | 134 | 0.084 | 0.088 | 0.081 |
| PIT | 74 | 0.058 | 0.076 | 0.060 |
| PVD | 77 | 0.023 | 0.037 | 0.023 |
| SAN | 19 | 0.067 | 0.099 | 0.076 |
| SATX | 135 | 0.060 | 0.057 | 0.056 |
| SDF | 22 | 0.025 | 0.021 | 0.016 |
| SEA | 136 | 0.067 | 0.062 | 0.062 |
| SFO | 134 | 0.039 | 0.045 | 0.037 |
| SGF | 63 | 0.046 | 0.049 | 0.046 |
| STL | 57 | 0.064 | 0.081 | 0.072 |
| TPA | 55 | 0.061 | 0.070 | 0.059 |
| TTN | 99 | 0.048 | 0.056 | 0.047 |
| WPB | 51 | 0.133 | 0.188 | 0.148 |

Market calibration (mid bucket -> realized Yes rate, n):

- 0.0-0.1: 0.01 (n=1998), model avg 0.04
- 0.1-0.2: 0.12 (n=276), model avg 0.13
- 0.2-0.3: 0.25 (n=165), model avg 0.19
- 0.3-0.4: 0.35 (n=136), model avg 0.34
- 0.4-0.5: 0.34 (n=211), model avg 0.36
- 0.5-0.6: 0.52 (n=155), model avg 0.53
- 0.6-0.7: 0.62 (n=130), model avg 0.66
- 0.7-0.8: 0.80 (n=123), model avg 0.75
- 0.8-0.9: 0.93 (n=151), model avg 0.80
- 0.9-1.0: 0.98 (n=320), model avg 0.92

## Forecasts: previous_day2 (stale: runs from D-2 and early D-1)

Rows 3667. Median spread 1c.

| Forecast | Brier |
|---|---|
| Climatology (base rate) | 0.1894 |
| Market mid, 11 AM ET D-1 | 0.0734 |
| Model (CV logistic on multi-model QPF) | 0.0804 |
| Market + model blend (CV) | 0.0718 |

Blend weights (full fit) [const, frac wet, log med, log max, logit mid]: [-0.97, 0.65, 0.1, 0.25, 0.97]

| Rule | Trades | Win rate | Avg P&L per contract (after taker fee) | t |
|---|---|---|---|---|
| model, edge>0.03 | 1317 | 0.49 | -0.17c | -0.2 |
| model, edge>0.06 | 970 | 0.49 | +0.65c | 0.5 |
| model, edge>0.10 | 689 | 0.46 | -0.70c | -0.4 |
| blend, edge>0.03 | 612 | 0.75 | +0.39c | 0.2 |
| blend, edge>0.06 | 217 | 0.68 | -1.42c | -0.5 |
| blend, edge>0.10 | 29 | 0.66 | +2.85c | 0.3 |

By city (model minus market Brier; negative = model better):

| City | n | Market | Model | Blend |
|---|---|---|---|---|
| ABQ | 62 | 0.094 | 0.090 | 0.092 |
| ATL | 135 | 0.098 | 0.112 | 0.099 |
| AUS | 134 | 0.067 | 0.064 | 0.063 |
| BOS | 130 | 0.064 | 0.074 | 0.060 |
| CHI | 135 | 0.076 | 0.064 | 0.067 |
| CLE | 14 | 0.050 | 0.057 | 0.051 |
| CLL | 78 | 0.079 | 0.077 | 0.080 |
| CMH | 77 | 0.058 | 0.076 | 0.061 |
| DAL | 136 | 0.049 | 0.054 | 0.045 |
| DC | 134 | 0.091 | 0.122 | 0.097 |
| DEN | 133 | 0.107 | 0.097 | 0.102 |
| DTW | 53 | 0.041 | 0.030 | 0.033 |
| EWR | 99 | 0.053 | 0.055 | 0.048 |
| HOU | 133 | 0.118 | 0.125 | 0.119 |
| IND | 60 | 0.064 | 0.056 | 0.059 |
| LAX | 132 | 0.046 | 0.034 | 0.039 |
| LEX | 79 | 0.047 | 0.059 | 0.047 |
| LV | 133 | 0.045 | 0.052 | 0.046 |
| MIA | 136 | 0.161 | 0.175 | 0.162 |
| MIN | 135 | 0.074 | 0.113 | 0.077 |
| MKE | 77 | 0.060 | 0.076 | 0.060 |
| NOLA | 134 | 0.113 | 0.115 | 0.108 |
| NYC | 133 | 0.081 | 0.084 | 0.075 |
| OKC | 136 | 0.070 | 0.079 | 0.071 |
| ORL | 3 | 0.141 | 0.233 | 0.165 |
| PHIL | 134 | 0.084 | 0.085 | 0.080 |
| PIT | 74 | 0.058 | 0.070 | 0.058 |
| PVD | 77 | 0.023 | 0.043 | 0.023 |
| SAN | 19 | 0.067 | 0.107 | 0.080 |
| SATX | 135 | 0.060 | 0.059 | 0.057 |
| SDF | 22 | 0.025 | 0.020 | 0.017 |
| SEA | 136 | 0.067 | 0.067 | 0.064 |
| SFO | 134 | 0.039 | 0.048 | 0.037 |
| SGF | 63 | 0.046 | 0.042 | 0.044 |
| STL | 57 | 0.064 | 0.070 | 0.069 |
| TPA | 55 | 0.061 | 0.073 | 0.059 |
| TTN | 99 | 0.048 | 0.060 | 0.047 |
| WPB | 51 | 0.133 | 0.190 | 0.147 |

Market calibration (mid bucket -> realized Yes rate, n):

- 0.0-0.1: 0.01 (n=1998), model avg 0.04
- 0.1-0.2: 0.12 (n=276), model avg 0.14
- 0.2-0.3: 0.25 (n=165), model avg 0.19
- 0.3-0.4: 0.35 (n=136), model avg 0.33
- 0.4-0.5: 0.34 (n=211), model avg 0.37
- 0.5-0.6: 0.52 (n=155), model avg 0.53
- 0.6-0.7: 0.62 (n=130), model avg 0.64
- 0.7-0.8: 0.80 (n=123), model avg 0.74
- 0.8-0.9: 0.93 (n=151), model avg 0.79
- 0.9-1.0: 0.98 (n=320), model avg 0.91

## Forecasts: previous_day1 (look-ahead: evening hours use runs issued after 11 AM ET)

Rows 3667. Median spread 1c.

| Forecast | Brier |
|---|---|
| Climatology (base rate) | 0.1894 |
| Market mid, 11 AM ET D-1 | 0.0734 |
| Model (CV logistic on multi-model QPF) | 0.0701 |
| Market + model blend (CV) | 0.0671 |

Blend weights (full fit) [const, frac wet, log med, log max, logit mid]: [-1.72, 1.57, 0.34, 0.26, 0.75]

| Rule | Trades | Win rate | Avg P&L per contract (after taker fee) | t |
|---|---|---|---|---|
| model, edge>0.03 | 1310 | 0.59 | +4.30c | 4.2 |
| model, edge>0.06 | 942 | 0.62 | +6.53c | 5.0 |
| model, edge>0.10 | 642 | 0.61 | +7.88c | 4.7 |
| blend, edge>0.03 | 902 | 0.78 | +7.25c | 5.7 |
| blend, edge>0.06 | 526 | 0.77 | +10.62c | 6.0 |
| blend, edge>0.10 | 258 | 0.78 | +17.13c | 6.7 |

By city (model minus market Brier; negative = model better):

| City | n | Market | Model | Blend |
|---|---|---|---|---|
| ABQ | 62 | 0.094 | 0.084 | 0.086 |
| ATL | 135 | 0.098 | 0.106 | 0.098 |
| AUS | 134 | 0.067 | 0.070 | 0.065 |
| BOS | 130 | 0.064 | 0.052 | 0.052 |
| CHI | 135 | 0.076 | 0.053 | 0.056 |
| CLE | 14 | 0.050 | 0.057 | 0.051 |
| CLL | 78 | 0.079 | 0.072 | 0.075 |
| CMH | 77 | 0.058 | 0.057 | 0.056 |
| DAL | 136 | 0.049 | 0.050 | 0.042 |
| DC | 134 | 0.091 | 0.105 | 0.090 |
| DEN | 133 | 0.107 | 0.095 | 0.097 |
| DTW | 53 | 0.041 | 0.037 | 0.036 |
| EWR | 99 | 0.053 | 0.049 | 0.047 |
| HOU | 133 | 0.118 | 0.115 | 0.114 |
| IND | 60 | 0.064 | 0.079 | 0.070 |
| LAX | 132 | 0.046 | 0.038 | 0.040 |
| LEX | 79 | 0.047 | 0.045 | 0.043 |
| LV | 133 | 0.045 | 0.041 | 0.040 |
| MIA | 136 | 0.161 | 0.152 | 0.150 |
| MIN | 135 | 0.074 | 0.071 | 0.065 |
| MKE | 77 | 0.060 | 0.061 | 0.053 |
| NOLA | 134 | 0.113 | 0.095 | 0.096 |
| NYC | 133 | 0.081 | 0.077 | 0.070 |
| OKC | 136 | 0.070 | 0.068 | 0.067 |
| ORL | 3 | 0.141 | 0.175 | 0.162 |
| PHIL | 134 | 0.084 | 0.085 | 0.077 |
| PIT | 74 | 0.058 | 0.061 | 0.056 |
| PVD | 77 | 0.023 | 0.030 | 0.021 |
| SAN | 19 | 0.067 | 0.082 | 0.066 |
| SATX | 135 | 0.060 | 0.048 | 0.050 |
| SDF | 22 | 0.025 | 0.022 | 0.013 |
| SEA | 136 | 0.067 | 0.057 | 0.059 |
| SFO | 134 | 0.039 | 0.038 | 0.036 |
| SGF | 63 | 0.046 | 0.046 | 0.046 |
| STL | 57 | 0.064 | 0.070 | 0.069 |
| TPA | 55 | 0.061 | 0.051 | 0.049 |
| TTN | 99 | 0.048 | 0.051 | 0.045 |
| WPB | 51 | 0.133 | 0.137 | 0.135 |

Market calibration (mid bucket -> realized Yes rate, n):

- 0.0-0.1: 0.01 (n=1998), model avg 0.03
- 0.1-0.2: 0.12 (n=276), model avg 0.12
- 0.2-0.3: 0.25 (n=165), model avg 0.18
- 0.3-0.4: 0.35 (n=136), model avg 0.33
- 0.4-0.5: 0.34 (n=211), model avg 0.37
- 0.5-0.6: 0.52 (n=155), model avg 0.54
- 0.6-0.7: 0.62 (n=130), model avg 0.66
- 0.7-0.8: 0.80 (n=123), model avg 0.78
- 0.8-0.9: 0.93 (n=151), model avg 0.82
- 0.9-1.0: 0.98 (n=320), model avg 0.93

Sanity: model-analysis precip >= 0.01 in agrees with settlement on 0.89 of 3810 market-days (station/day mapping check).

