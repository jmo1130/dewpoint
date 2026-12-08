"""Turns model guidance into a probability distribution over the integer daily high or low."""
import math
import statistics

from .config import WEIGHTS, HOURLY_ADJ_F, SIGMA_FLOOR, SIGMA_INFLATE


def norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def blend(det, nws_value, ens_members, kind="high"):
    """det: {model: extreme_F}; nws_value: float|None; ens_members: [extreme_F].
    Returns (mu_raw, components). Hourly-derived extremes get HOURLY_ADJ_F[kind] added;
    the NWS forecast is already a max/min-temperature forecast."""
    adj = HOURLY_ADJ_F[kind]
    comps = {}
    for m, v in det.items():
        comps[m] = v + adj
    if nws_value is not None:
        comps["nws"] = float(nws_value)
    if len(ens_members) >= 10:
        comps["ens_mean"] = statistics.fmean(ens_members) + adj
    if not comps:
        return None, comps
    wsum = sum(WEIGHTS.get(k, 1.0) for k in comps)
    mu = sum(WEIGHTS.get(k, 1.0) * v for k, v in comps.items()) / wsum
    return mu, comps


def spread(comps, ens_members, lead):
    """Std dev combining ensemble spread with model disagreement, inflated and floored."""
    ens_sd = statistics.pstdev(ens_members) if len(ens_members) >= 10 else 0.0
    vals = list(comps.values())
    dis_sd = statistics.pstdev(vals) if len(vals) >= 3 else 0.0
    sd = SIGMA_INFLATE * math.sqrt(ens_sd ** 2 + 0.5 * dis_sd ** 2)
    floor = SIGMA_FLOOR.get(lead, SIGMA_FLOOR[max(SIGMA_FLOOR)])
    return max(sd, floor)


def integer_pmf(mu, sigma, obs_floor=None, obs_ceiling=None):
    """P(value == k) for integer k, using a normal with +/-0.5 continuity bins.
    obs_floor: a max already observed today (the high cannot finish lower).
    obs_ceiling: a min already observed today (the low cannot finish higher)."""
    lo = int(math.floor(mu - 7 * sigma))
    hi = int(math.ceil(mu + 7 * sigma))
    if obs_floor is not None:
        hi = max(hi, int(obs_floor) + 1)
    if obs_ceiling is not None:
        lo = min(lo, int(obs_ceiling) - 1)
    pmf = {}
    for k in range(lo, hi + 1):
        pmf[k] = norm_cdf((k + 0.5 - mu) / sigma) - norm_cdf((k - 0.5 - mu) / sigma)
    if obs_floor is not None:
        pmf = {k: (p if k >= obs_floor else 0.0) for k, p in pmf.items()}
    if obs_ceiling is not None:
        pmf = {k: (p if k <= obs_ceiling else 0.0) for k, p in pmf.items()}
    tot = sum(pmf.values())
    if tot <= 0:
        # the observation is far outside the forecast: put all mass on the bound
        bound = obs_floor if obs_floor is not None else obs_ceiling
        return {int(bound if bound is not None else round(mu)): 1.0}
    return {k: p / tot for k, p in pmf.items()}


def sameday_low_pmf(mu, sigma, ceiling, offset_pmf, rest_shift):
    """P(low == k) when the morning low is already in.
    low = min(M, R): M = ceiling - U, U ~ offset_pmf (the already-observed morning low);
    R ~ Normal(mu + rest_shift, sigma) (the minimum over the rest of the day)."""
    b = int(ceiling)
    lo = int(math.floor(mu + rest_shift - 7 * sigma)) - max(offset_pmf) - 1

    def p_ge(k):  # P(min(M, R) >= k) = P(M >= k) * P(R >= k)
        pm = sum(p for u, p in offset_pmf.items() if b - u >= k)
        pr = 1 - norm_cdf((k - 0.5 - mu - rest_shift) / sigma)
        return pm * pr

    pmf = {k: p_ge(k) - p_ge(k + 1) for k in range(lo, b + 1)}
    pmf = {k: p for k, p in pmf.items() if p > 0}
    tot = sum(pmf.values())
    if tot <= 0:
        return {b: 1.0}
    return {k: p / tot for k, p in pmf.items()}


def bracket_prob(pmf, lo, hi):
    return sum(p for k, p in pmf.items()
               if (lo is None or k >= lo) and (hi is None or k <= hi))


def in_bracket(x, lo, hi):
    return (lo is None or x >= lo) and (hi is None or x <= hi)
