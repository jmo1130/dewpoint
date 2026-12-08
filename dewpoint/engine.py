import datetime as dt
import json
import math
import os
from collections import defaultdict

from . import sources as src
from .config import (CITIES, KINDS, BIAS_WINDOW_DAYS, BIAS_PRIOR_N, BIAS_POOL_PRIOR_N, BIAS_CAP_F,
                     SAMEDAY_LOW_OFFSET_PMF, SAMEDAY_LOW_REST_SHIFT_F, HOURLY_ADJ_F)
from .db import connect, insert_forecast, ROOT

REPORTS = os.environ.get("DEWPOINT_REPORTS") or os.path.join(ROOT, "reports")
from .model import blend, spread, integer_pmf, sameday_low_pmf, bracket_prob, in_bracket


def local_today(city, now=None):
    now = now or dt.datetime.utcnow()
    return (now + dt.timedelta(hours=city["lst"])).date()


SERIES_KEY = {"high": "series", "low": "low_series"}


def learned_bias(con, city_key, kind, lead, before_date):
    """Correction (F) to add to the raw blend, learned from settled days in the window.

    Two parts: a lean shared by every city for this market kind and lead (models tend to run
    warm or cold together in a given pattern, so this learns from many cities a day), plus
    each city's own steadier deviation from it. Both shrink toward zero when data is thin."""
    start = (before_date - dt.timedelta(days=BIAS_WINDOW_DAYS)).isoformat()
    rows = con.execute(
        """SELECT f.city, f.mu_raw, s.value FROM forecasts f
           JOIN settlements s ON s.city = f.city AND s.date = f.target_date AND s.kind = f.kind
           WHERE f.kind=? AND f.lead=? AND f.target_date>=? AND f.target_date<?
             AND f.id IN (SELECT MIN(id) FROM forecasts GROUP BY city, kind, target_date, lead)""",
        (kind, lead, start, before_date.isoformat())).fetchall()
    errs = [(r["city"], r["value"] - r["mu_raw"]) for r in rows if r["mu_raw"] is not None]
    if not errs:
        return 0.0
    pooled = sum(e for _c, e in errs) / (len(errs) + BIAS_POOL_PRIOR_N)
    own = [e - pooled for c, e in errs if c == city_key]
    city = sum(own) / (len(own) + BIAS_PRIOR_N) if own else 0.0
    return max(-BIAS_CAP_F, min(BIAS_CAP_F, pooled + city))


def snapshot_taken_today(after_utc_hour=14):
    """run_ts of today's daily snapshot if one was already logged (UTC day, after 14:00 UTC,
    i.e. after Kalshi opens tomorrow's books at 10 AM ET), else None."""
    now = dt.datetime.utcnow()
    since = now.replace(hour=after_utc_hour, minute=0, second=0, microsecond=0)
    if now < since:
        return None
    r = connect().execute("SELECT MIN(run_ts) t FROM forecasts WHERE run_ts >= ?",
                          (since.isoformat() + "Z",)).fetchone()
    return r["t"]


def market_mid(b):
    """Mid price as a probability, or None when the book is empty (e.g. not yet open)."""
    bid, ask = b["yes_bid"] or 0, b["yes_ask"] or 0
    if 0 < ask <= 100 and ask >= bid:
        return (bid + ask) / 200
    if bid > 0:
        return bid / 100
    return None


def run(cities=None, leads=(0, 1), dry=False, kinds=KINDS):
    con = connect()
    now = dt.datetime.utcnow().replace(microsecond=0)
    run_ts = now.isoformat() + "Z"
    summary = []
    fan = {}
    for key in cities or CITIES:
        c = CITIES[key]
        today = local_today(c, now)
        dates = [today + dt.timedelta(days=l) for l in leads]
        print(f"\n== {key} {c['name']}  (local day {today})")
        det = src.openmeteo_deterministic(c, dates, rest_from=now if 0 in leads else None,
                                          rest_day=today)
        ens = src.openmeteo_ensemble(c, dates)
        try:
            nws = src.nws_forecast(c)
        except RuntimeError as e:
            print(f"  [skip] NWS forecast: {e}")
            nws = {"high": {}, "low": {}}
        obs = {}
        if 0 in leads:
            try:
                obs = dict(zip(("high", "low", "n"), src.nws_obs_so_far(c, today)))
            except RuntimeError as e:
                print(f"  [skip] obs: {e}")
        for kind in kinds:
            series = c.get(SERIES_KEY[kind])
            if not series:
                continue
            rest = _rest_extreme(det.get("rest") or {}, kind)
            for lead, d in zip(leads, dates):
                row = _forecast_one(con, key, c, kind, series, lead, d, run_ts,
                                    det[kind], ens[kind], nws[kind], obs if lead == 0 else {}, dry,
                                    rest if lead == 0 else None)
                if row:
                    summary.append(row)
        try:
            fan[key] = _fan(key, c, dates, ens, summary)
        except Exception as e:  # the fan chart is a nice-to-have; never lose the run over it
            print(f"  [skip] fan: {e!r}")
    if not dry and fan:
        _write_fan(fan, run_ts)
    return summary


def _fan(key, c, dates, ens, rows):
    """Hourly ensemble paths for the members-area chart, centred on our forecast for each kind."""
    import statistics
    out = {}
    for d in dates:
        paths = (ens.get("paths") or {}).get(d) or []
        if len(paths) < 5:
            continue
        start = src.day_window_utc(d, c["lst"])[0]
        shift = {}
        for kind, pick in (("high", max), ("low", min)):
            mine = [r for r in rows if r["city"] == key and r["kind"] == kind
                    and r["target_date"] == d.isoformat()]
            if mine:
                shift[kind] = round(mine[-1]["mu"] - statistics.median(pick(p) for p in paths), 1)
        step = max(1, len(paths) // 30)
        out[d.isoformat()] = dict(
            t0=start.strftime("%Y-%m-%dT%H:%MZ"), n=len(paths), shift=shift,
            paths=[[round(v, 1) for v in p] for p in paths[::step][:30]],
            highs=sorted(round(max(p), 1) for p in paths),
            lows=sorted(round(min(p), 1) for p in paths))
    return out


def _write_fan(fan, run_ts):
    """site/_members/fan.json: the latest run's hourly paths per city (members only)."""
    outdir = os.path.join(os.environ.get("DEWPOINT_SITE") or os.path.join(ROOT, "site"), "_members")
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "fan.json")
    try:
        with open(path, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = {}
    cities = old.get("cities", {}) if old.get("runTs", "")[:10] == run_ts[:10] else {}
    cities.update({k: v for k, v in fan.items() if v})
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(dict(runTs=run_ts, cities=cities), fh, separators=(",", ":"))


def _rest_extreme(rest, kind):
    """Median across models of the rest-of-today max (high) or min (low), hourly-adjusted."""
    vals = sorted(v[0] if kind == "high" else v[1] for v in rest.values())
    if not vals:
        return None
    n = len(vals)
    med = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2
    return round(med + HOURLY_ADJ_F[kind], 2)


def _forecast_one(con, key, c, kind, series, lead, d, run_ts, det, ens, nws, obs, dry, rest=None):
    det_d = {m: v[d] for m, v in det.items() if d in v}
    members = ens.get(d, [])
    mu_raw, comps = blend(det_d, nws.get(d), members, kind)
    if mu_raw is None:
        print(f"  {kind} {d}: no guidance, skipped")
        return None
    bound = obs.get(kind)
    bias = learned_bias(con, key, kind, lead, d)
    mu = mu_raw + bias
    sigma = spread(comps, members, lead)
    if kind == "low" and bound is not None:
        pmf = sameday_low_pmf(mu, sigma, bound, SAMEDAY_LOW_OFFSET_PMF, SAMEDAY_LOW_REST_SHIFT_F)
    else:
        pmf = integer_pmf(mu, sigma, obs_floor=bound if kind == "high" else None)
    try:
        ev, brs = src.kalshi_brackets(series, d)
    except RuntimeError as e:
        print(f"  [skip] Kalshi {series} {d}: {e}")
        ev, brs = src.kalshi_event_ticker(series, d), []
    mids = [market_mid(b) for b in brs]
    live = brs and all(m is not None for m in mids) and sum(mids) > 0
    tot = sum(mids) if live else 1.0
    for b, m in zip(brs, mids):
        b["model_p"] = bracket_prob(pmf, b["lo"], b["hi"])
        b["market_p"] = m / tot if live else None
    row = dict(run_ts=run_ts, city=key, kind=kind, target_date=d.isoformat(), lead=lead,
               event_ticker=ev, mu_raw=mu_raw, bias=bias, mu=mu, sigma=sigma,
               obs_bound=bound, n_obs=obs.get("n", 0), rest_extreme=rest, n_models=len(comps),
               n_ens=len(members), components={k: round(v, 2) for k, v in comps.items()})
    if not dry:
        insert_forecast(con, row, brs)
    word = "max" if kind == "high" else "min"
    print(f"  {kind:<4} {d} lead {lead}: mu {mu:.1f}F (raw {mu_raw:.1f}, bias {bias:+.1f}) "
          f"sd {sigma:.1f}  models {len(comps)}  ens {len(members)}"
          + (f"  obs {word} so far {bound}" if bound is not None else ""))
    for b in brs:
        rng = f"{b['lo'] if b['lo'] is not None else '':>4}-{b['hi'] if b['hi'] is not None else '':<4}"
        mk = f"{b['market_p']:5.1%}" if b["market_p"] is not None else "  n/a"
        edge = f"{b['model_p'] - b['market_p']:+.1%}" if b["market_p"] is not None else ""
        print(f"     {rng} model {b['model_p']:5.1%}  mkt {mk}  "
              f"bid/ask {b['yes_bid'] or 0:.0f}/{b['yes_ask'] or 0:.0f}  edge {edge}")
    if brs and not live:
        print("     (Kalshi book not open yet; market prices not logged for this date)")
    if not brs:
        print("     (no Kalshi brackets found for this date)")
    return row


def settle(days_back=10, kinds=KINDS):
    """Stores the official high and low for each completed day. Primary source is the value
    Kalshi itself settled on (market expiration_value); the NWS CLI report is stored alongside
    as a cross-check and used when Kalshi hasn't finalised yet."""
    con = connect()
    now = dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    for key, c in CITIES.items():
        today = local_today(c)
        days = [today - dt.timedelta(days=i) for i in range(1, days_back + 1)]
        cli = {}
        try:
            cli = {d: vals for d, (vals, _i) in src.nws_cli_reports(c).items()}
        except RuntimeError as e:
            print(f"  [warn] {key} NWS CLI: {e}")
        for kind in kinds:
            series = c.get(SERIES_KEY[kind])
            if not series:
                continue
            have = {r["date"] for r in con.execute(
                "SELECT date FROM settlements WHERE city=? AND kind=? AND kalshi_value IS NOT NULL",
                (key, kind))}
            n = 0
            for d in days:
                if d.isoformat() in have:
                    continue
                kv = None
                try:
                    _ev, brs = src.kalshi_brackets(series, d)
                    vals = {b["expiration_value"] for b in brs if b["status"] in ("finalized", "settled")
                            and b["expiration_value"] not in (None, "")}
                    if len(vals) == 1:
                        kv = int(round(float(vals.pop())))
                except RuntimeError as e:
                    print(f"  [warn] {key} Kalshi {series} {d}: {e}")
                cv = cli.get(d, {}).get(kind)
                if kv is None and cv is None:
                    continue
                value = kv if kv is not None else cv
                if kv is not None and cv is not None and kv != cv:
                    print(f"  [note] {key} {kind} {d}: Kalshi settled {kv}, NWS CLI says {cv}")
                con.execute(
                    """INSERT INTO settlements (city, date, kind, value, kalshi_value, cli_value, source, fetched_ts)
                       VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(city, date, kind) DO UPDATE SET
                       value=excluded.value, kalshi_value=excluded.kalshi_value, cli_value=excluded.cli_value,
                       source=excluded.source, fetched_ts=excluded.fetched_ts""",
                    (key, d.isoformat(), kind, value, kv, cv, "Kalshi" if kv is not None else "NWS CLI", now))
                n += 1
            con.commit()
            print(f"{key} {kind}: {n} days settled or updated")


def kalshi_fee_cents(price_cents):
    p = price_cents / 100
    return math.ceil(7 * p * (1 - p) * 100) / 100  # 0.07*P*(1-P) per contract, in cents


def score(write=True, edge_min=0.05):
    """Scores the first priced snapshot of each (city, kind, date, lead) against settlement."""
    con = connect()
    rows = con.execute(
        """SELECT f.*, s.value AS actual FROM forecasts f
           JOIN settlements s ON s.city=f.city AND s.date=f.target_date AND s.kind=f.kind
           WHERE f.id IN (SELECT MIN(id) FROM forecasts x
                          WHERE EXISTS (SELECT 1 FROM brackets b WHERE b.forecast_id = x.id
                                        AND b.market_p IS NOT NULL)
                          GROUP BY city, kind, target_date, lead)
           ORDER BY f.kind, f.target_date, f.city, f.lead""").fetchall()
    per = defaultdict(lambda: dict(n=0, bm=0.0, bk=0.0, llm=0.0, llk=0.0, mae=0.0,
                                   hit_m=0, hit_k=0, pnl=0.0, trades=0))
    calib = defaultdict(lambda: {"model": defaultdict(lambda: [0, 0.0, 0]),
                                 "market": defaultdict(lambda: [0, 0.0, 0])})
    log = []
    for f in rows:
        brs = con.execute("SELECT * FROM brackets WHERE forecast_id=?", (f["id"],)).fetchall()
        if not brs or any(b["market_p"] is None for b in brs):
            continue  # no live market to compare against
        hi = f["actual"]
        outcome = [1 if in_bracket(hi, b["lo"], b["hi"]) else 0 for b in brs]
        if sum(outcome) != 1:
            continue  # brackets didn't cover the outcome cleanly; skip
        bm = sum((b["model_p"] - o) ** 2 for b, o in zip(brs, outcome))
        bk = sum((b["market_p"] - o) ** 2 for b, o in zip(brs, outcome))
        win = outcome.index(1)
        pm = max(brs[win]["model_p"], 1e-4)
        pk = max(brs[win]["market_p"], 1e-4)
        top_m = max(range(len(brs)), key=lambda i: brs[i]["model_p"])
        top_k = max(range(len(brs)), key=lambda i: brs[i]["market_p"])
        pnl, trades = 0.0, 0
        for b, o in zip(brs, outcome):
            for k in ("model", "market"):
                p = b["model_p"] if k == "model" else b["market_p"]
                bin_ = min(int(p * 10), 9)
                cal = calib[f["kind"]][k][bin_]
                cal[0] += 1; cal[1] += p; cal[2] += o
            ask, bid = b["yes_ask"], b["yes_bid"]
            if ask and 0 < ask < 100 and b["model_p"] - ask / 100 >= edge_min:
                pnl += o * 100 - ask - kalshi_fee_cents(ask); trades += 1
            elif bid and 0 < bid < 100 and (1 - b["model_p"]) - (100 - bid) / 100 >= edge_min:
                pnl += (1 - o) * 100 - (100 - bid) - kalshi_fee_cents(100 - bid); trades += 1
        kd = f["kind"]
        for k in (f"{kd} ALL", f"{kd} lead {f['lead']}", f"{kd} {f['city']} lead {f['lead']}"):
            a = per[k]
            a["n"] += 1; a["bm"] += bm; a["bk"] += bk
            a["llm"] += -math.log(pm); a["llk"] += -math.log(pk)
            a["mae"] += abs(f["mu"] - hi)
            a["hit_m"] += int(top_m == win); a["hit_k"] += int(top_k == win)
            a["pnl"] += pnl; a["trades"] += trades
        log.append(dict(win_label=bracket_label(brs[win]["lo"], brs[win]["hi"]),
                        win_bin_m=[(b["model_p"], o) for b, o in zip(brs, outcome)],
                        win_bin_k=[(b["market_p"], o) for b, o in zip(brs, outcome)],
                        date=f["target_date"], city=f["city"], kind=f["kind"], lead=f["lead"],
                        mu=f["mu"], sigma=f["sigma"], actual=hi, p_model=brs[win]["model_p"],
                        p_market=brs[win]["market_p"], brier_model=bm, brier_market=bk, pnl=pnl,
                        top_m=top_m == win, top_k=top_k == win, trades=trades))
    if write:
        write_report(per, calib, log)
        export_site()
    return per, calib, log


def write_report(per, calib, log):
    os.makedirs(REPORTS, exist_ok=True)
    L = [f"# Dewpoint scorecard", "",
         f"Generated {dt.datetime.utcnow():%Y-%m-%d %H:%M} UTC. First priced snapshot per city, market, day and "
         "lead, settled on the value Kalshi resolved on (NWS Daily Climate Report via The Weather Company). "
         "Market = Kalshi mid price at the time of the snapshot, normalised per event.", ""]
    if not log:
        L += ["No settled forecasts yet. The first scores appear the morning after the first run."]
    for kind in KINDS:
        klog = [r for r in log if r["kind"] == kind]
        if not klog:
            continue
        L += [f"## Daily {kind}s", "",
              "| Slice | Days | Brier model | Brier market | Log loss model | Log loss market | "
              "Top bracket hit model | Top bracket hit market | Mean abs err (F) | Paper P&L (c) | Trades |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        keys = [k for k in per if k.startswith(kind + " ")]
        for k in sorted(keys, key=lambda s: (not s.endswith("ALL"), s.count(" ") > 2, s)):
            a = per[k]; n = a["n"]
            L.append(f"| {k[len(kind) + 1:]} | {n} | {a['bm']/n:.3f} | {a['bk']/n:.3f} | {a['llm']/n:.2f} | "
                     f"{a['llk']/n:.2f} | {a['hit_m']/n:.0%} | {a['hit_k']/n:.0%} | {a['mae']/n:.1f} | "
                     f"{a['pnl']:+.0f} | {a['trades']} |")
        L += ["", f"### Calibration, daily {kind}s (bracket level)", "",
              "| Forecast bin | Model n | Model said | Happened | Market n | Market said | Happened |",
              "|---|---|---|---|---|---|---|"]
        cal = calib[kind]
        fm = lambda c: (f"{c[1]/c[0]:.0%}", f"{c[2]/c[0]:.0%}") if c[0] else ("", "")
        for i in range(10):
            m = cal["model"].get(i, [0, 0, 0]); k = cal["market"].get(i, [0, 0, 0])
            L.append(f"| {i*10}-{i*10+10}% | {m[0]} | {fm(m)[0]} | {fm(m)[1]} | {k[0]} | {fm(k)[0]} | {fm(k)[1]} |")
        L.append("")
    if log:
        L += ["Lower Brier and log loss are better. Paper P&L buys YES (or NO) at the quoted ask when the "
              "model's edge is at least 5 points, one contract each, net of Kalshi's taker fee.", "",
              "## Daily log", "",
              "| Date | City | Market | Lead | Forecast | Actual | P(model) on winner | P(market) on winner | Paper P&L |",
              "|---|---|---|---|---|---|---|---|---|"]
        for r in reversed(log[-400:]):
            L.append(f"| {r['date']} | {r['city']} | {r['kind']} | {r['lead']} | {r['mu']:.1f} ± {r['sigma']:.1f} | "
                     f"{r['actual']} | {r['p_model']:.0%} | {r['p_market']:.0%} | {r['pnl']:+.0f} |")
    path = os.path.join(REPORTS, "scorecard.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    with open(os.path.join(REPORTS, "scorecard.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(slices=per, log=[{k: v for k, v in r.items() if not k.startswith("win_bin")}
                                        for r in log]), fh, indent=1, default=str)
    print(f"Wrote {path}")


def discover():
    """Lists Kalshi's weather series so the city list can be checked against what trades."""
    for s in src.kalshi_series_list():
        t = s.get("ticker", "")
        if "HIGH" not in t and "LOW" not in t:
            continue
        srcs = "; ".join(x.get("url", "") for x in s.get("settlement_sources") or [])
        print(f"{t:<16} {s.get('title','')[:50]:<50} {srcs}")


# ---------- website feed (data contract in site/README.md) ----------

SITE_LEAD = 1   # the published board is tomorrow's, snapshotted at the 11 AM ET run


def bracket_label(lo, hi):
    if lo is None:
        return f"\u2264{hi}\u00b0"
    if hi is None:
        return f"\u2265{lo}\u00b0"
    return f"{lo}\u2013{hi}\u00b0"


def _short_city(key):
    return CITIES[key]["name"].split(" (")[0]


def export_site(outdir=None):
    """Writes site/board.json and site/scorecard.json for the Dewpoint website."""
    outdir = outdir or os.environ.get("DEWPOINT_SITE") or os.path.join(ROOT, "site")
    os.makedirs(outdir, exist_ok=True)
    con = connect()
    # board: latest run's lead-1 forecasts that have live market prices
    # The public site shows daily highs only; lows build a private track record first.
    last = con.execute("SELECT MAX(run_ts) r FROM forecasts WHERE lead=? AND kind='high'",
                       (SITE_LEAD,)).fetchone()["r"]
    cities, for_date, quoted = [], None, None
    if last:
        for f in con.execute("SELECT * FROM forecasts WHERE run_ts=? AND lead=? AND kind='high' "
                             "ORDER BY city", (last, SITE_LEAD)):
            brs = con.execute("SELECT * FROM brackets WHERE forecast_id=? ORDER BY COALESCE(lo,-999)",
                              (f["id"],)).fetchall()
            if not brs or any(b["market_p"] is None for b in brs):
                continue
            for_date = f["target_date"]
            rows = [dict(bracket=bracket_label(b["lo"], b["hi"]),
                         market=int(round(((b["yes_bid"] or 0) + (b["yes_ask"] or 0)) / 2)),
                         fair=int(round(b["model_p"] * 100))) for b in brs]
            best = max(rows, key=lambda r: abs(r["fair"] - r["market"]))
            gap = best["fair"] - best["market"]
            note = (f"Model {f['mu']:.1f}\u00b0 \u00b1 {f['sigma']:.1f}. "
                    + (f"Largest gap: {best['bracket']} at {best['market']}\u00a2 vs {best['fair']}% fair."
                       if abs(gap) >= 3 else "Model and market agree; no edge."))
            cities.append(dict(station=CITIES[f["city"]]["station"], city=_short_city(f["city"]),
                               ourHigh=f"{round(f['mu'])}\u00b0", note=note, brackets=rows))
        ts = dt.datetime.fromisoformat(last.rstrip("Z"))
        et = ts - dt.timedelta(hours=5)
        quoted = et.strftime("%I:%M %p ET").lstrip("0").replace("AM", "a.m.").replace("PM", "p.m.")
    board = dict(sample=False,
                 forDate=dt.date.fromisoformat(for_date).strftime("%a %b %d").replace(" 0", " ") if for_date else None,
                 quotedAt=quoted, cities=cities)
    with open(os.path.join(outdir, "board.json"), "w", encoding="utf-8") as fh:
        json.dump(board, fh, ensure_ascii=False, indent=1)

    # scorecard: lead-1 snapshots only, i.e. exactly what the board published
    per, _cal, log_all = score(write=False)
    # The site and the members area show daily highs only (lows build a private record first).
    per = {k[len("high "):]: v for k, v in per.items() if k.startswith("high ")}
    log_all = [dict(r, high=r["actual"]) for r in log_all if r["kind"] == "high"]
    log = [r for r in log_all if r["lead"] == SITE_LEAD]
    sc = dict(sample=False, from_=None, to=None, updated=dt.date.today().isoformat(),
              summary=dict(gradedDays=0), cities=[], rolling=[], reliability=[],
              latestSettles=dict(date=None, rows=[]), csv=None)
    if log:
        dates = sorted({r["date"] for r in log})
        bm = sum(r["brier_model"] for r in log) / len(log)
        bk = sum(r["brier_market"] for r in log) / len(log)
        sc.update(from_=dates[0], to=dates[-1])
        sc["summary"] = dict(windowDays=len(dates), gradedDays=len(dates), brier=round(bm, 3),
                             marketBrier=round(bk, 3), skill=round(1 - bm / bk, 4) if bk else None,
                             bracketsGraded=sum(len(r["win_bin_m"]) for r in log))
        by_city = defaultdict(list)
        for r in log:
            by_city[r["city"]].append(r)
        sc["cities"] = [dict(city=_short_city(k), station=CITIES[k]["station"],
                             brier=round(sum(x["brier_model"] for x in v) / len(v), 3),
                             marketBrier=round(sum(x["brier_market"] for x in v) / len(v), 3))
                        for k, v in by_city.items()]
        for d in dates:
            win = [r for r in log if dt.date.fromisoformat(d) - dt.timedelta(days=6)
                   <= dt.date.fromisoformat(r["date"]) <= dt.date.fromisoformat(d)]
            sc["rolling"].append(dict(date=d, brier=round(sum(r["brier_model"] for r in win) / len(win), 3),
                                      marketBrier=round(sum(r["brier_market"] for r in win) / len(win), 3)))
        bins = defaultdict(lambda: [[0, 0], [0, 0]])
        for r in log:
            for i, key in ((0, "win_bin_m"), (1, "win_bin_k")):
                for p, o in r[key]:
                    b = bins[min(int(p * 10), 9)][i]
                    b[0] += 1; b[1] += o
        sc["reliability"] = [dict(p=round(i / 10 + 0.05, 2),
                                  ours=round(v[0][1] / v[0][0], 3) if v[0][0] else None,
                                  market=round(v[1][1] / v[1][0], 3) if v[1][0] else None)
                             for i, v in sorted(bins.items())]
        latest = [r for r in log if r["date"] == dates[-1]]
        sc["latestSettles"] = dict(date=dates[-1], rows=[
            dict(city=_short_city(r["city"]), cliHigh=r["actual"], bracket=r["win_label"],
                 ours=int(round(r["p_model"] * 100)), market=int(round(r["p_market"] * 100)))
            for r in latest])
    sc["from"] = sc.pop("from_")
    with open(os.path.join(outdir, "scorecard.json"), "w", encoding="utf-8") as fh:
        json.dump(sc, fh, ensure_ascii=False, indent=1)
    print(f"Wrote site feed to {outdir}")
    # members-only feed (site/_members/), served only through the signed-in API
    from .members import export_members
    export_members(per, log_all, os.path.join(outdir, "_members"))
