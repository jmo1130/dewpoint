"""Cities, stations and model settings for the Dewpoint engine.

Each city maps a Kalshi daily-high series to the NWS station whose Daily
Climate Report (CLI) settles it. Run `python -m dewpoint discover` to check
these against Kalshi's live series list (it prints each series' settlement
source so the station can be confirmed).
"""

USER_AGENT = "dewpoint-research/0.1 (personal research; contact via repo owner)"

CITIES = {
    # key: (kalshi series, ICAO station, CLI issuing code, WFO, lat, lon, LST offset hours, display name)
    "NYC": dict(series="KXHIGHNY", station="KNYC", cli="NYC", wfo="OKX", lat=40.7789, lon=-73.9692, lst=-5, name="New York (Central Park)"),
    "CHI": dict(series="KXHIGHCHI", station="KMDW", cli="MDW", wfo="LOT", lat=41.7842, lon=-87.7553, lst=-6, name="Chicago (Midway)"),
    "MIA": dict(series="KXHIGHMIA", station="KMIA", cli="MIA", wfo="MFL", lat=25.7881, lon=-80.3169, lst=-5, name="Miami (MIA)"),
    "AUS": dict(series="KXHIGHAUS", station="KAUS", cli="AUS", wfo="EWX", lat=30.1831, lon=-97.6799, lst=-6, name="Austin (Bergstrom)"),
    "DEN": dict(series="KXHIGHDEN", station="KDEN", cli="DEN", wfo="BOU", lat=39.8466, lon=-104.6562, lst=-7, name="Denver (DEN)"),
    "PHL": dict(series="KXHIGHPHIL", station="KPHL", cli="PHL", wfo="PHI", lat=39.8733, lon=-75.2268, lst=-5, name="Philadelphia (PHL)"),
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
    "nws": 2.0,
    "ncep_nbm_conus": 2.0,
    "gfs_hrrr": 1.0,
    "ecmwf_ifs025": 1.5,
    "gfs_seamless": 1.0,
    "icon_seamless": 1.0,
    "gem_seamless": 0.75,
    "ens_mean": 1.0,
}

# Hourly model output misses the peak between hours; ASOS max runs warmer.
HOURLY_MAX_ADJ_F = 0.6

# Spread floor by lead (days). Ensemble spread is under-dispersive at short range.
SIGMA_FLOOR = {0: 1.3, 1: 1.8, 2: 2.3}
SIGMA_INFLATE = 1.15

# Bias learning: shrink rolling mean error toward 0 with this pseudo-count.
BIAS_WINDOW_DAYS = 30
BIAS_PRIOR_N = 10

KALSHI_BASE = "https://api.elections.kalshi.com/trade-api/v2"
