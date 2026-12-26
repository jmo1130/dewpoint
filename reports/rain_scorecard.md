# Rain desk scorecard: Kalshi daily rain (research, not public)

City-days scored live: 639 over 17 days.

- Model Brier (logged 11 AM ET the day before): 0.0621
- Market Brier at the same moment (mid): 0.0482 on 601 city-days
- Blend (model + market price) Brier: 0.0475
- Blend paper trades with edge > 0.06 after the taker fee: 37, average +18.1 cents per contract, total +6.70 dollars per 1-lot

## Where we may have an edge, by city

Backtest = tools/rain_backtest.py clean hybrid, 11 AM ET D-1, 2026-07-15 to 2026-12-06. Brier, lower is better. Trades = blend vs market with > 0.06 edge after fees, P&L in cents per contract. A live call needs 40+ city-days; one city's backtest lead can be luck (38 cities tested).

| City | Status | Backtest n | BT market | BT model | BT blend | BT trades | BT P&L | Live n | Live market | Live model | Live blend | Live trades | Live P&L |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CHI (Chicago (O'Hare)) | watch: backtest lead | 135 | 0.076 | 0.060 | 0.066 | 14 | +18.1 | 16 | 0.059 | 0.070 | 0.057 | 0 |  |
| LAX (Los Angeles) | watch: backtest lead | 132 | 0.046 | 0.032 | 0.039 | 8 | +30.4 | 16 | 0.005 | 0.006 | 0.003 | 0 |  |
| DTW (Detroit) | watch: backtest lead | 53 | 0.041 | 0.029 | 0.032 | 3 | +29.9 | 16 | 0.028 | 0.037 | 0.018 | 3 | +20.5 |
| CLL (College Station) | watch: backtest lead | 78 | 0.079 | 0.068 | 0.077 | 3 | -5.7 | 16 | 0.078 | 0.050 | 0.068 | 4 | +28.5 |
| EWR (Newark) | watch: backtest lead | 99 | 0.053 | 0.044 | 0.045 | 5 | +39.0 | 16 | 0.006 | 0.021 | 0.004 | 0 |  |
| DEN (Denver) | watch: backtest lead | 133 | 0.107 | 0.099 | 0.102 | 9 | -2.8 | 16 | 0.025 | 0.022 | 0.024 | 0 |  |
| NYC (New York (Central Park)) | watch: backtest lead | 133 | 0.081 | 0.080 | 0.075 | 8 | +4.0 | 16 | 0.026 | 0.024 | 0.025 | 0 |  |
| SEA (Seattle) | watch: backtest lead | 136 | 0.067 | 0.062 | 0.062 | 10 | +18.6 | 16 | 0.061 | 0.051 | 0.046 | 2 | +43.3 |
| BOS (Boston) | watch: backtest lead | 130 | 0.064 | 0.071 | 0.060 | 11 | -1.8 | 16 | 0.001 | 0.031 | 0.002 | 0 |  |
| DAL (Dallas (DFW)) | watch: backtest lead | 136 | 0.049 | 0.047 | 0.044 | 4 | +34.5 | 16 | 0.025 | 0.027 | 0.025 | 0 |  |
| SATX (San Antonio) | watch: backtest lead | 135 | 0.060 | 0.057 | 0.056 | 6 | +15.7 | 16 | 0.133 | 0.158 | 0.146 | 1 | +25.6 |
| SDF (Louisville) | no edge in backtest | 22 | 0.025 | 0.021 | 0.016 | 3 | +35.2 | 16 | 0.066 | 0.093 | 0.073 | 1 | -62.7 |
| NOLA (New Orleans) | no edge in backtest | 134 | 0.113 | 0.113 | 0.107 | 21 | +4.8 | 16 | 0.011 | 0.069 | 0.017 | 0 |  |
| PHIL (Philadelphia) | no edge in backtest | 134 | 0.084 | 0.088 | 0.081 | 11 | +9.0 | 16 | 0.027 | 0.049 | 0.027 | 1 | +30.5 |
| AUS (Austin) | no edge in backtest | 134 | 0.067 | 0.068 | 0.064 | 5 | +20.2 | 16 | 0.172 | 0.153 | 0.180 | 1 | +48.2 |
| IND (Indianapolis) | no edge in backtest | 60 | 0.064 | 0.061 | 0.061 | 4 | +3.1 | 16 | 0.072 | 0.115 | 0.081 | 2 | -24.9 |
| TPA (Tampa) | no edge in backtest | 55 | 0.061 | 0.070 | 0.059 | 6 | +7.4 | 16 | 0.048 | 0.124 | 0.061 | 1 | -47.7 |
| SFO (San Francisco) | no edge in backtest | 134 | 0.039 | 0.045 | 0.037 | 6 | -26.7 | 16 | 0.052 | 0.068 | 0.059 | 0 |  |
| MIA (Miami) | no edge in backtest | 136 | 0.161 | 0.164 | 0.159 | 23 | +7.7 | 12 | 0.152 | 0.142 | 0.155 | 1 | +33.4 |
| ABQ (Albuquerque) | no edge in backtest | 62 | 0.094 | 0.096 | 0.093 | 3 | +4.1 | 16 | 0.003 | 0.005 | 0.002 | 1 | +17.0 |
| TTN (Trenton) | no edge in backtest | 99 | 0.048 | 0.056 | 0.047 | 4 | +1.1 | 16 | 0.013 | 0.029 | 0.009 | 1 | +26.6 |
| MKE (Milwaukee) | no edge in backtest | 77 | 0.060 | 0.071 | 0.060 | 4 | +7.9 | 16 | 0.040 | 0.041 | 0.032 | 2 | +27.1 |
| LEX (Lexington) | no edge in backtest | 79 | 0.047 | 0.052 | 0.047 | 2 | +22.3 | 16 | 0.102 | 0.074 | 0.096 | 3 | +24.1 |
| HOU (Houston (Hobby)) | no edge in backtest | 133 | 0.118 | 0.122 | 0.118 | 21 | -4.6 | 16 | 0.022 | 0.007 | 0.011 | 1 | +42.3 |
| PVD (Providence) | no edge in backtest | 77 | 0.023 | 0.037 | 0.023 | 5 | +3.8 | 16 | 0.014 | 0.032 | 0.018 | 0 |  |
| LV (Las Vegas) | no edge in backtest | 133 | 0.045 | 0.051 | 0.046 | 2 | -2.7 | 16 | 0.000 | 0.001 | 0.000 | 0 |  |
| SGF (Springfield MO) | no edge in backtest | 63 | 0.045 | 0.049 | 0.046 | 1 | +34.4 | 16 | 0.082 | 0.075 | 0.081 | 0 |  |
| OKC (Oklahoma City) | no edge in backtest | 136 | 0.070 | 0.079 | 0.071 | 7 | -18.3 | 16 | 0.028 | 0.030 | 0.023 | 1 | +41.3 |
| CMH (Columbus) | no edge in backtest | 77 | 0.058 | 0.064 | 0.059 | 4 | -22.1 | 16 | 0.019 | 0.044 | 0.011 | 2 | +26.1 |
| ATL (Atlanta) | no edge in backtest | 135 | 0.098 | 0.119 | 0.101 | 14 | -26.5 | 16 | 0.090 | 0.206 | 0.103 | 1 | -37.6 |
| PIT (Pittsburgh) | no edge in backtest | 74 | 0.058 | 0.076 | 0.060 | 5 | -3.0 | 15 | 0.039 | 0.072 | 0.032 | 1 | +53.3 |
| CLE (Cleveland) | no edge in backtest | 14 | 0.050 | 0.064 | 0.053 | 0 |  | 16 | 0.017 | 0.098 | 0.018 | 0 |  |
| MIN (Minneapolis) | no edge in backtest | 135 | 0.073 | 0.107 | 0.077 | 11 | +1.9 | 16 | 0.068 | 0.074 | 0.070 | 0 |  |
| DC (Washington) | no edge in backtest | 134 | 0.091 | 0.118 | 0.095 | 18 | -19.2 | 16 | 0.048 | 0.009 | 0.030 | 3 | +28.9 |
| SAN (San Diego) | no edge in backtest | 19 | 0.067 | 0.099 | 0.076 | 3 | -29.2 | 15 | 0.000 | 0.003 | 0.000 | 0 |  |
| STL (St. Louis) | no edge in backtest | 57 | 0.064 | 0.081 | 0.072 | 2 | -71.8 | 16 | 0.035 | 0.043 | 0.030 | 0 |  |
| WPB (West Palm Beach) | no edge in backtest | 51 | 0.133 | 0.188 | 0.148 | 6 | -60.4 | 16 | 0.091 | 0.130 | 0.094 | 0 |  |
| ORL (Orlando) | no edge in backtest | 3 | 0.141 | 0.201 | 0.160 | 0 |  | 15 | 0.100 | 0.097 | 0.097 | 4 | +5.5 |
