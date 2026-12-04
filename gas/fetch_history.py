"""Research fetch for the gas price desk. Runs in GitHub Actions (the dev container has no
network). Pulls Kalshi AAA gas series, their settled markets and hourly price candles, plus
free wholesale/retail history. Every source is best-effort: a failure is logged, not fatal.
Writes gas/data/raw/*.json.gz and gas/data/fetch_log.txt."""
import datetime as dt
import gzip
import json
import os
import sys
import time

import requests

K = "https://api.elections.kalshi.com/trade-api/v2"
OUT = os.path.join(os.path.dirname(__file__), "data", "raw")
os.makedirs(OUT, exist_ok=True)
LOG = []
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (research script)", "Accept": "*/*"})


def log(*a):
    msg = " ".join(str(x) for x in a)
    print(msg, flush=True)
    LOG.append(msg)


def get(url, params=None, tries=4, raw=False):
    last = None
    for i in range(tries):
        try:
            r = S.get(url, params=params, timeout=40)
            if r.status_code == 200:
                return r.content if raw else r.json()
            last = f"HTTP {r.status_code} {r.text[:200]}"
            if r.status_code == 429:
                time.sleep(3 * (i + 1))
                continue
            if r.status_code in (400, 401, 403, 404):
                break
        except Exception as e:  # noqa
            last = repr(e)
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{url} {params} -> {last}")


def save(name, obj):
    with gzip.open(os.path.join(OUT, name + ".json.gz"), "wt") as f:
        json.dump(obj, f)
    log(f"saved {name}")


def paged(path, params, key):
    out, cursor = [], None
    while True:
        p = dict(params, limit=1000)
        if cursor:
            p["cursor"] = cursor
        j = get(K + path, p)
        out += j.get(key, [])
        cursor = j.get("cursor")
        if not cursor or not j.get(key):
            return out
        time.sleep(0.15)


def kalshi():
    # 1) every series whose ticker mentions gas
    allseries = []
    for cat in [None, "Economics", "Commodities", "Financials"]:
        try:
            j = get(K + "/series", {"category": cat} if cat else {"include_volume": "true"})
            allseries += j.get("series") or []
        except RuntimeError as e:
            log("series list fail", cat, e)
    seen, gas = set(), []
    for s in allseries:
        t = s.get("ticker", "")
        if t in seen:
            continue
        seen.add(t)
        if t.startswith("KXAAAGAS") or t in ("KXAAAEVM",):
            gas.append(s)
    log(f"{len(gas)} gas-like series:", sorted(s['ticker'] for s in gas))
    save("kalshi_gas_series", gas)
    try:
        log("historical cutoff", get(K + "/historical/cutoff"))
    except RuntimeError as e:
        log("cutoff fail", e)

    markets = {}
    for s in gas:
        t = s["ticker"]
        ms = []
        for path in ["/markets", "/historical/markets"]:
            try:
                got = paged(path, {"series_ticker": t}, "markets")
                ms += got
                log(f"{t} {path}: {len(got)}")
            except RuntimeError as e:
                log(f"{t} {path} fail", e)
        markets[t] = ms
    save("kalshi_gas_markets", markets)
    return markets


def candles(markets, series_list, max_per_series=4000):
    """Hourly candles for each market in the chosen series (open to close)."""
    out = {}
    for st in series_list:
        ms = markets.get(st, [])
        ms = [m for m in ms if m.get("open_time") and m.get("close_time")]
        ms.sort(key=lambda m: m["close_time"], reverse=True)
        ms = ms[:max_per_series]
        log(f"candles {st}: {len(ms)} markets")
        ok = fail = 0
        for m in ms:
            o = int(dt.datetime.fromisoformat(m["open_time"].replace("Z", "+00:00")).timestamp())
            c = int(dt.datetime.fromisoformat(m["close_time"].replace("Z", "+00:00")).timestamp())
            p = {"start_ts": o - 3600, "end_ts": c + 3600, "period_interval": 60}
            got = None
            for path in [f"/series/{st}/markets/{m['ticker']}/candlesticks",
                         f"/historical/markets/{m['ticker']}/candlesticks"]:
                try:
                    got = get(K + path, p, tries=2).get("candlesticks")
                    if got:
                        break
                except RuntimeError:
                    pass
            if got:
                out[m["ticker"]] = got
                ok += 1
            else:
                fail += 1
                if fail <= 5:
                    log("candle fail", m["ticker"])
            time.sleep(0.07)
        log(f"candles {st}: ok {ok} fail {fail}")
    return out


def external():
    srcs = {
        # FRED csv needs no key
        "fred_GASREGW": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=GASREGW",
        "fred_GASREGCOVW": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=GASREGCOVW",
        "fred_DGASNYH": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGASNYH",
        "fred_DGASUSGULF": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGASUSGULF",
        "fred_DCOILWTICO": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILWTICO",
        "fred_DCOILBRENTEU": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU",
    }
    for name, url in srcs.items():
        try:
            save(name, get(url, raw=True).decode())
        except Exception as e:  # noqa
            log(name, "fail", e)
    for sym in ["RB=F", "CL=F", "HO=F", "BZ=F"]:
        for rng, iv in [("10y", "1d"), ("730d", "60m")]:
            name = f"yahoo_{sym.replace('=', '')}_{iv}"
            for host in ["query1", "query2"]:
                try:
                    j = get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}",
                            {"range": rng, "interval": iv, "includePrePost": "true"})
                    save(name, j)
                    break
                except Exception as e:  # noqa
                    log(name, host, "fail", e)
    # EIA spot + retail spreadsheets (no key)
    eia = {
        "eia_rbob_nyh_spot_daily": "https://www.eia.gov/dnav/pet/hist_xls/EER_EPMRR_PF4_Y35NY_DPGd.xls",
        "eia_rbob_la_spot_daily": "https://www.eia.gov/dnav/pet/hist_xls/EER_EPMRR_PF4_RGC_DPGd.xls",
        "eia_conv_gulf_spot_daily": "https://www.eia.gov/dnav/pet/hist_xls/EER_EPMRU_PF4_RGC_DPGd.xls",
        "eia_retail_weekly_us": "https://www.eia.gov/dnav/pet/hist_xls/EMM_EPMR_PTE_NUS_DPGw.xls",
    }
    import base64
    for name, url in eia.items():
        try:
            save(name, base64.b64encode(get(url, raw=True)).decode())
        except Exception as e:  # noqa
            log(name, "fail", e)
    # AAA pages: today's snapshot (current/yesterday/week/month/year) for national + states
    for name, url in {"aaa_national_html": "https://gasprices.aaa.com/",
                      "aaa_states_html": "https://gasprices.aaa.com/state-gas-price-averages/"}.items():
        try:
            save(name, get(url, raw=True).decode("utf-8", "replace"))
        except Exception as e:  # noqa
            log(name, "fail", e)


def candles2():
    """Second pass: weekly + monthly national, and the busiest state dailies."""
    with gzip.open(os.path.join(OUT, "kalshi_gas_markets.json.gz"), "rt") as f:
        mk = json.load(f)
    out = candles(mk, ["KXAAAGASW", "KXAAAGASM"], max_per_series=3000)
    save("kalshi_gas_candles_wm", out)
    out = {}
    for st in ["KXAAAGASDCA", "KXAAAGASDFL", "KXAAAGASDTX", "KXAAAGASDNY"]:
        out.update(candles(mk, [st], max_per_series=700))
    save("kalshi_gas_candles_states", out)


if __name__ == "__main__":
    what = sys.argv[1:] or ["candles2"]
    try:
        if "kalshi" in what:
            mk = kalshi()
        if "candles2" in what:
            candles2()
        if "external" in what:
            external()
        if "kalshi" in what:
            # national daily only for now (state series can follow)
            save("kalshi_gas_candles", candles(mk, ["KXAAAGASD"]))
    finally:
        with open(os.path.join(os.path.dirname(__file__), "data", "fetch_log.txt"), "w") as f:
            f.write("\n".join(LOG) + "\n")
