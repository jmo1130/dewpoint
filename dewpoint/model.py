"""Turns model guidance into a probability distribution over the integer daily high."""
import math
import statistics

from .config import WEIGHTS, HOURLY_MAX_ADJ_F, SIGMA_FLOOR, SIGMA_INFLATE


def norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def blend(det, nws_high, ens_members):
    """det: {model: max_F}; nws_high: float|None; ens_members: [max_F].
    Returns (mu_raw, components). Hourly-derived maxes get HOURLY_MAX_ADJ_F added;
    the NWS forecast is already a max-temperature forecast."""
    comps = {}
    for m, v in det.items():
        comps[m] = v + HOURLY_MAX_ADJ_F
    if nws_high is not None:
        comps["nws"] = float(nws_high)
    if len(ens_members) >= 10:
        comps["ens_mean"] = statistics.fmean(ens_members) + HOURLY_MAX_ADJ_F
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


def integer_pmf(mu, sigma, obs_floor=None):
    """P(high == k) for integer k, using a normal with +/-0.5 continuity bins.
    If obs_floor is given (max already observed today), the high cannot be lower."""
    lo = int(math.floor(mu - 7 * sigma))
    hi = int(math.ceil(mu + 7 * sigma))
    if obs_floor is not None:
        hi = max(hi, int(obs_floor) + 1)
    pmf = {}
    for k in range(lo, hi + 1):
        pmf[k] = norm_cdf((k + 0.5 - mu) / sigma) - norm_cdf((k - 0.5 - mu) / sigma)
    if obs_floor is not None:
        pmf = {k: (p if k >= obs_floor else 0.0) for k, p in pmf.items()}
        if obs_floor > hi:
            pmf = {int(obs_floor): 1.0}
    tot = sum(pmf.values())
    if tot <= 0:
        return {int(round(mu)): 1.0}
    return {k: p / tot for k, p in pmf.items()}


def bracket_prob(pmf, lo, hi):
    return sum(p for k, p in pmf.items()
               if (lo is None or k >= lo) and (hi is None or k <= hi))


def in_bracket(x, lo, hi):
    return (lo is None or x >= lo) and (hi is None or x <= hi)
