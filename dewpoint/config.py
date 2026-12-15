"""Cities, stations and model settings for the Dewpoint engine.

Each city maps a Kalshi daily-high series to the NWS station whose Daily
Climate Report (CLI) settles it. Run `python -m dewpoint discover` to check
these against Kalshi's live series list (it prints each series' settlement
source so the station can be confirmed).
"""

USER_AGENT = "dewpoint-research/0.1 (personal research; contact via repo owner)"

CITIES = {
    # key: (kalshi series, ICAO station, CLI issuing code, WFO, lat, lon, LST offset hours, display name)
    "NYC": dict(series="KXHIGHNY", low_series="KXLOWTNYC", station="KNYC", cli="NYC", wfo="OKX", lat=40.7789, lon=-73.9692, lst=-5, name="New York (Central Park)"),
    "CHI": dict(series="KXHIGHCHI", low_series="KXLOWTCHI", station="KMDW", cli="MDW", wfo="LOT", lat=41.7842, lon=-87.7553, lst=-6, name="Chicago (Midway)"),
    "MIA": dict(series="KXHIGHMIA", low_series="KXLOWTMIA", station="KMIA", cli="MIA", wfo="MFL", lat=25.7881, lon=-80.3169, lst=-5, name="Miami (MIA)"),
    "AUS": dict(series="KXHIGHAUS", low_series="KXLOWTAUS", station="KAUS", cli="AUS", wfo="EWX", lat=30.1831, lon=-97.6799, lst=-6, name="Austin (Bergstrom)"),
    "DEN": dict(series="KXHIGHDEN", low_series="KXLOWTDEN", station="KDEN", cli="DEN", wfo="BOU", lat=39.8466, lon=-104.6562, lst=-7, name="Denver (DEN)"),
    "PHL": dict(series="KXHIGHPHIL", low_series="KXLOWTPHIL", station="KPHL", cli="PHL", wfo="PHI", lat=39.8733, lon=-75.2268, lst=-5, name="Philadelphia (PHL)"),
    # Added 2026-11-30, ordered by Kalshi volume on Nov 30 (contracts traded that day)
    "LAX": dict(series="KXHIGHLAX", low_series="KXLOWTLAX", station="KLAX", cli="LAX", wfo="LOX", lat=33.9381, lon=-118.3889, lst=-8, name="Los Angeles (LAX)"),
    "DC": dict(series="KXHIGHTDC", low_series="KXLOWTDC", station="KDCA", cli="DCA", wfo="LWX", lat=38.8483, lon=-77.0342, lst=-5, name="Washington (Reagan National)"),
    "BOS": dict(series="KXHIGHTBOS", low_series="KXLOWTBOS", station="KBOS", cli="BOS", wfo="BOX", lat=42.3606, lon=-71.0097, lst=-5, name="Boston (Logan)"),
    "ATL": dict(series="KXHIGHTATL", low_series="KXLOWTATL", station="KATL", cli="ATL", wfo="FFC", lat=33.6297, lon=-84.4422, lst=-5, name="Atlanta (Hartsfield)"),
    "LAS": dict(series="KXHIGHTLV", low_series="KXLOWTLV", station="KLAS", cli="LAS", wfo="VEF", lat=36.0719, lon=-115.1634, lst=-8, name="Las Vegas (Harry Reid)"),
    "DFW": dict(series="KXHIGHTDAL", low_series="KXLOWTDAL", station="KDFW", cli="DFW", wfo="FWD", lat=32.8974, lon=-97.0220, lst=-6, name="Dallas (DFW)"),
    "PHX": dict(series="KXHIGHTPHX", low_series="KXLOWTPHX", station="KPHX", cli="PHX", wfo="PSR", lat=33.4278, lon=-112.0036, lst=-7, name="Phoenix (Sky Harbor)"),
    "SFO": dict(series="KXHIGHTSFO", low_series="KXLOWTSFO", station="KSFO", cli="SFO", wfo="MTR", lat=37.6197, lon=-122.3647, lst=-8, name="San Francisco (SFO)"),
    "OKC": dict(series="KXHIGHTOKC", low_series="KXLOWTOKC", station="KOKC", cli="OKC", wfo="OUN", lat=35.3889, lon=-97.6006, lst=-6, name="Oklahoma City (Will Rogers)"),
    "HOU": dict(series="KXHIGHTHOU", low_series="KXLOWTHOU", station="KHOU", cli="HOU", wfo="HGX", lat=29.6375, lon=-95.2825, lst=-6, name="Houston (Hobby)"),
    "SAT": dict(series="KXHIGHTSATX", low_series="KXLOWTSATX", station="KSAT", cli="SAT", wfo="EWX", lat=29.5442, lon=-98.4839, lst=-6, name="San Antonio (SAT)"),
    "SEA": dict(series="KXHIGHTSEA", low_series="KXLOWTSEA", station="KSEA", cli="SEA", wfo="SEW", lat=47.4447, lon=-122.3136, lst=-8, name="Seattle (Sea-Tac)"),
}

# Deterministic models pulled from Open-Meteo (free, no key). Failures are skipped.
DETERMINISTIC_MODELS = [
    "ncep_nbm_conus",   # National Blend of Models
    "gfs_seamless",
    "gfs_hrrr",
    "ecmwf_ifs025",
    "icon_seamless",
    "gem_seamless",
]

# Ensembles from Open-Meteo's ensemble API: used for spread.
ENSEMBLE_MODELS = ["gfs025", "ecmwf_ifs025"]

# Starting blend weights (re-weighted later from the track record).
WEIGHTS = {
    "nws": 2.0,          # NWS point forecast (daytime high / overnight low)
    "ncep_nbm_conus": 2.0,
    "gfs_hrrr": 1.0,
    "ecmwf_ifs025": 1.5,
    "gfs_seamless": 1.0,
    "icon_seamless": 1.0,
    "gem_seamless": 0.75,
    "ens_mean": 1.0,
}

# Market kinds: daily high (series) and daily low (low_series). Both settle on the same
# NWS climate station and report.
KINDS = ("high", "low")

# Hourly model output misses the extreme between hours: the ASOS max runs warmer and the
# ASOS min runs colder than the hourly values.
HOURLY_ADJ_F = {"high": 0.6, "low": -0.6}

# Spread floor by lead (days). Ensemble spread is under-dispersive at short range.
SIGMA_FLOOR = {0: 1.3, 1: 1.8, 2: 2.3}
SIGMA_INFLATE = 1.15

# Bias learning: shrink rolling mean error toward 0 with this pseudo-count.
BIAS_WINDOW_DAYS = 7     # was 30; shortened 2026-12-15 (tools/calib_backtest.py: day-ahead highs Dec 8-14 Brier 0.727 -> 0.722)
BIAS_POOL_PRIOR_N = 4    # shared lean across all cities (same market kind and lead): learns fast
BIAS_PRIOR_N = 10        # each city's own deviation from that shared lean: learns slowly
BIAS_CAP_F = 4.0

# Same-day lows: by the 11 AM ET run the morning low has usually already happened. The day's
# low is then the lower of (a) the morning low already observed and (b) the rest of the day's
# minimum. (a): offset of the settled low below the logged ceiling (min of the station's
# hourly obs, rounded up), from settled same-day lows Dec 2-6: 0F 25%, 1F 60%, 2F 15%.
# (b): the whole-day forecast min shifted warmer, since the coldest hours may be behind us.
# Backtest (tools/calib_backtest.py): same-day lows Brier 0.57 -> 0.47.
SAMEDAY_LOW_OFFSET_PMF = {0: 0.25, 1: 0.60, 2: 0.15}
SAMEDAY_LOW_REST_SHIFT_F = 1.5

KALSHI_BASE = "https://api.elections.kalshi.com/trade-api/v2"
