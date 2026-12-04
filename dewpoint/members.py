"""Members-area feed for the Dewpoint website.

Writes site/_members/, which the public site never serves: Vercel only reads it
from inside the members API functions (site/api/members/), after a sign-in check.

  desk.json                 latest run, every city, today (lead 0) and tomorrow (lead 1),
                            daily highs and daily lows
  fan.json                  hourly forecast paths per city (written by engine.run, not here)
  scores.json               detailed scorecard: per lead, per city, full graded log
  archive/index.json        list of archived days
  archive/YYYY-MM-DD.json   the published (first, lead-1) snapshot for that day, with its settle
"""
import datetime as dt
import json
import os
from collections import defaultdict

from .config import CITIES
from .db import connect, ROOT

LEAD_LABEL = {0: "Same day", 1: "Day ahead"}


def _label(lo, hi):
    if lo is None:
        return f"≤{hi}°"
    if hi is None:
        return f"≥{lo}°"
    return f"{lo}–{hi}°"


def _in(v, lo, hi):
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def _short(key):
    return CITIES[key]["name"].split(" (")[0]


def _date_label(d):
    return dt.date.fromisoformat(d).strftime("%a %b %d").replace(" 0", " ")


def _et(run_ts):
    ts = dt.datetime.fromisoformat(run_ts.rstrip("Z")) - dt.timedelta(hours=5)
    return ts.strftime("%I:%M %p ET").lstrip("0").replace("AM", "a.m.").replace("PM", "p.m.")


def _city_block(con, f, settled=None):
    brs = con.execute("SELECT * FROM brackets WHERE forecast_id=? ORDER BY COALESCE(lo,-999)",
                      (f["id"],)).fetchall()
    if not brs or any(b["market_p"] is None for b in brs):
        return None
    rows = []
    for b in brs:
        bid, ask = b["yes_bid"] or 0, b["yes_ask"] or 0
        mid = int(round((bid + ask) / 2))
        fair = int(round(b["model_p"] * 100))
        row = dict(bracket=_label(b["lo"], b["hi"]), lo=b["lo"], hi=b["hi"], ticker=b["ticker"], bid=int(round(bid)),
                   ask=int(round(ask)), market=mid, fair=fair, edge=fair - mid, volume=b["volume"])
        if settled is not None:
            row["won"] = _in(settled, b["lo"], b["hi"])
        rows.append(row)
    best = max(rows, key=lambda r: abs(r["edge"]))
    c = CITIES[f["city"]]
    kind = f["kind"] if "kind" in f.keys() else "high"
    try:
        comps = json.loads(f["components"] or "{}")
    except (TypeError, ValueError):
        comps = {}
    nws = comps.pop("nws", None)
    out = dict(key=f["city"], kind=kind, station=c["station"], city=_short(f["city"]), name=c["name"],
               series=c["series"] if kind == "high" else c.get("low_series"), lst=c["lst"],
               targetDate=f["target_date"], nModels=f["n_models"],
               mu=round(f["mu"], 1), sigma=round(f["sigma"], 1), ourHigh=f"{round(f['mu'])}°",
               obsMaxSoFar=f["obs_max_so_far"], bestBracket=best["bracket"], bestEdge=best["edge"],
               # Spread of the individual forecasts, unnamed on purpose (see disclosure rule),
               # and the official NWS point forecast as a public benchmark.
               sources=sorted(round(v, 1) for v in comps.values()),
               nws=round(nws) if nws is not None else None,
               brackets=rows)
    if settled is not None:
        out["settled"] = settled
    return out


def _desk(con):
    last = con.execute("SELECT MAX(run_ts) r FROM forecasts WHERE kind='high'").fetchone()["r"]
    boards = []
    if last:
        for kind in ("high", "low"):
            for lead in (1, 0):
                cities, for_date = [], None
                for f in con.execute("SELECT * FROM forecasts WHERE run_ts=? AND lead=? AND kind=? "
                                     "ORDER BY city", (last, lead, kind)):
                    blk = _city_block(con, f)
                    if blk:
                        for_date = f["target_date"]
                        cities.append(blk)
                if cities:
                    boards.append(dict(kind=kind, lead=lead, label=LEAD_LABEL.get(lead, f"Lead {lead}"),
                                       forDate=for_date, forDateLabel=_date_label(for_date),
                                       cities=cities))
    return dict(updated=dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
                runTs=last, quotedAt=_et(last) if last else None, boards=boards)


def _scores(per, log):
    def agg(a):
        n = a["n"]
        return dict(days=n, brier=round(a["bm"] / n, 3), marketBrier=round(a["bk"] / n, 3),
                    skill=round(1 - a["bm"] / a["bk"], 4) if a["bk"] else None,
                    logLoss=round(a["llm"] / n, 3), marketLogLoss=round(a["llk"] / n, 3),
                    topHit=round(a["hit_m"] / n, 3), marketTopHit=round(a["hit_k"] / n, 3),
                    mae=round(a["mae"] / n, 2), paperPnl=round(a["pnl"]), trades=a["trades"])
    leads = {}
    cities = defaultdict(dict)
    for k, a in per.items():
        if not a["n"]:
            continue
        if k.startswith("lead "):
            leads[k.split()[1]] = agg(a)
        elif " lead " in k:
            city, lead = k.split(" lead ")
            cities[city][lead] = agg(a)
    rel = {}
    for lead in sorted({r["lead"] for r in log}):
        bins = defaultdict(lambda: [[0, 0], [0, 0]])
        for r in (x for x in log if x["lead"] == lead):
            for i, key in ((0, "win_bin_m"), (1, "win_bin_k")):
                for p, o in r[key]:
                    b = bins[min(int(p * 10), 9)][i]
                    b[0] += 1; b[1] += o
        rel[str(lead)] = [dict(p=round(i / 10 + 0.05, 2),
                               ours=round(v[0][1] / v[0][0], 3) if v[0][0] else None,
                               oursN=v[0][0],
                               market=round(v[1][1] / v[1][0], 3) if v[1][0] else None,
                               marketN=v[1][0]) for i, v in sorted(bins.items())]
    rows = [dict(date=r["date"], city=_short(r["city"]), key=r["city"],
                 station=CITIES[r["city"]]["station"], lead=r["lead"], mu=round(r["mu"], 1),
                 sigma=round(r["sigma"], 1), high=r["high"], bracket=r["win_label"],
                 pModel=round(r["p_model"], 3), pMarket=round(r["p_market"], 3),
                 brier=round(r["brier_model"], 3), marketBrier=round(r["brier_market"], 3),
                 paperPnl=round(r["pnl"], 1), ourTop=bool(r.get("top_m")), mktTop=bool(r.get("top_k")),
                 trades=r.get("trades", 0)) for r in log]
    dates = sorted({r["date"] for r in log})
    return dict(updated=dt.date.today().isoformat(), from_=dates[0] if dates else None,
                to=dates[-1] if dates else None, all=agg(per["ALL"]) if per.get("ALL", {}).get("n") else None,
                leads=leads,
                cities=[dict(key=k, city=_short(k), station=CITIES[k]["station"], leads=v)
                        for k, v in sorted(cities.items()) if k in CITIES],
                reliability=rel, log=list(reversed(rows)))


def _archive(con, outdir):
    adir = os.path.join(outdir, "archive")
    os.makedirs(adir, exist_ok=True)
    settles = {(r["city"], r["date"]): r["value"] for r in con.execute(
        "SELECT city, date, value FROM settlements WHERE kind='high'")}
    first = con.execute(
        """SELECT f.* FROM forecasts f WHERE f.lead=1 AND f.id IN (
             SELECT MIN(id) FROM forecasts x WHERE x.lead=1 AND x.kind='high' AND EXISTS (
               SELECT 1 FROM brackets b WHERE b.forecast_id=x.id AND b.market_p IS NOT NULL)
             GROUP BY city, target_date)
           ORDER BY target_date, city""").fetchall()
    by_date = defaultdict(list)
    for f in first:
        by_date[f["target_date"]].append(f)
    index = []
    for d, fs in sorted(by_date.items()):
        cities = [b for b in (_city_block(con, f, settles.get((f["city"], d))) for f in fs) if b]
        if not cities:
            continue
        settled = [c for c in cities if "settled" in c]
        hits = sum(1 for c in settled for b in c["brackets"] if b["won"] and b["fair"] > b["market"])
        quoted = min(f["run_ts"] for f in fs)
        with open(os.path.join(adir, f"{d}.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(date=d, dateLabel=_date_label(d), quotedAt=_et(quoted), cities=cities),
                      fh, ensure_ascii=False, indent=1)
        index.append(dict(date=d, dateLabel=_date_label(d), cities=len(cities), settled=len(settled),
                          weFavoured=hits))
    with open(os.path.join(adir, "index.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(days=list(reversed(index))), fh, ensure_ascii=False, indent=1)
    return len(index)


def export_members(per, log, outdir=None):
    outdir = outdir or os.path.join(os.environ.get("DEWPOINT_SITE") or os.path.join(ROOT, "site"), "_members")
    os.makedirs(outdir, exist_ok=True)
    con = connect()
    with open(os.path.join(outdir, "desk.json"), "w", encoding="utf-8") as fh:
        json.dump(_desk(con), fh, ensure_ascii=False, indent=1)
    sc = _scores(per, log)
    sc["from"] = sc.pop("from_")
    with open(os.path.join(outdir, "scores.json"), "w", encoding="utf-8") as fh:
        json.dump(sc, fh, ensure_ascii=False, indent=1)
    n = _archive(con, outdir)
    print(f"Wrote members feed to {outdir} ({n} archived days)")
