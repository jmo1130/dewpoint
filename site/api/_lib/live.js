// Live view of today's market for one city: Kalshi prices through the climate day,
// the station's observations so far, and our probabilities re-priced for what has
// already been observed. Public data only (Kalshi market data, api.weather.gov);
// no keys. Kept server-side so the re-pricing isn't shipped in public JavaScript.
"use strict";

const KALSHI = "https://api.elections.kalshi.com/trade-api/v2";
const NWS = "https://api.weather.gov";
const UA = "Dewpoint members desk (desk@dewpoint.markets)";
const TTL_MS = 60 * 1000;
const cache = new Map(); // warm-instance cache: key -> { at, data }

async function getJson(url, timeoutMs) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs || 8000);
  try {
    const r = await fetch(url, { headers: { "User-Agent": UA, Accept: "application/json" }, signal: ctl.signal });
    if (!r.ok) throw new Error(url.split("?")[0] + " → HTTP " + r.status);
    return await r.json();
  } finally { clearTimeout(t); }
}

const cents = (m, f) => {
  if (m[f] != null) return Number(m[f]);
  const d = m[f + "_dollars"];
  return d == null || d === "" ? null : Number(d) * 100;
};
const mid = (bid, ask) => (ask > 0 && ask <= 100 && ask >= bid ? (bid + ask) / 2 : bid > 0 ? bid : null);

/* Same integer-bin re-pricing the engine uses, with today's observed bound applied. */
function erf(x) {
  const s = Math.sign(x), a = Math.abs(x), t = 1 / (1 + 0.3275911 * a);
  const y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-a * a);
  return s * y;
}
const cdf = (z) => 0.5 * (1 + erf(z / Math.SQRT2));
function pmf(mu, sigma, floor, ceiling) {
  let lo = Math.floor(mu - 7 * sigma), hi = Math.ceil(mu + 7 * sigma);
  if (floor != null) hi = Math.max(hi, floor + 1);
  if (ceiling != null) lo = Math.min(lo, ceiling - 1);
  const p = {};
  let tot = 0;
  for (let k = lo; k <= hi; k++) {
    let v = cdf((k + 0.5 - mu) / sigma) - cdf((k - 0.5 - mu) / sigma);
    if ((floor != null && k < floor) || (ceiling != null && k > ceiling)) v = 0;
    p[k] = v; tot += v;
  }
  if (tot <= 0) { const b = floor != null ? floor : ceiling; return { [b]: 1 }; }
  for (const k in p) p[k] /= tot;
  return p;
}
const inB = (k, lo, hi) => (lo == null || k >= lo) && (hi == null || k <= hi);

function dayWindow(c) {
  const [y, m, d] = c.targetDate.split("-").map(Number);
  const start = Date.UTC(y, m - 1, d, -c.lst);
  return { start, end: start + 86400000 };
}

async function observations(c, w) {
  const j = await getJson(`${NWS}/stations/${c.station}/observations?start=${new Date(w.start).toISOString().replace(/\.\d+Z$/, "Z")}`);
  const pts = [];
  for (const f of j.features || []) {
    const p = f.properties || {};
    const ts = Date.parse(p.timestamp);
    const v = p.temperature && p.temperature.value;
    if (v == null || !(ts >= w.start && ts < w.end)) continue;
    pts.push([ts, Math.round((v * 9 / 5 + 32) * 10) / 10]);
  }
  pts.sort((a, b) => a[0] - b[0]);
  return pts;
}

async function priceHistory(series, tickers, w) {
  const now = Math.floor(Date.now() / 1000);
  const start = Math.max(Math.floor(w.start / 1000) - 12 * 3600, now - 36 * 3600);
  const out = {};
  await Promise.all(tickers.map(async (t) => {
    try {
      const j = await getJson(`${KALSHI}/series/${series}/markets/${t}/candlesticks?start_ts=${start}&end_ts=${now}&period_interval=60`);
      out[t] = (j.candlesticks || []).map((k) => {
        const b = k.yes_bid ? cents(k.yes_bid, "close") : null, a = k.yes_ask ? cents(k.yes_ask, "close") : null;
        const m = b != null && a != null ? mid(b, a) : k.price ? cents(k.price, "close") : null;
        return [k.end_period_ts * 1000, m == null ? null : Math.round(m)];
      }).filter((x) => x[1] != null);
    } catch (e) { out[t] = []; }
  }));
  return out;
}

async function live(desk, key, kind) {
  const board = (desk.boards || []).find((b) => (b.kind || "high") === kind && b.lead === 0);
  const c = board && board.cities.find((x) => x.key === key);
  if (!c) return null;
  const ck = kind + ":" + key + ":" + c.targetDate;
  const hit = cache.get(ck);
  if (hit && Date.now() - hit.at < TTL_MS) return hit.data;

  const w = dayWindow(c);
  const tickers = c.brackets.map((b) => b.ticker);
  const event = tickers[0].slice(0, tickers[0].lastIndexOf("-"));
  const series = event.slice(0, event.lastIndexOf("-"));
  const [mk, obs, hist] = await Promise.all([
    getJson(`${KALSHI}/markets?event_ticker=${event}&limit=100`).catch(() => ({ markets: [] })),
    Date.now() > w.start ? observations(c, w).catch(() => null) : Promise.resolve([]),
    priceHistory(series, tickers, w),
  ]);
  const byT = {};
  for (const m of mk.markets || []) byT[m.ticker] = m;

  // Observed bound so far, conservative like the engine's: whole-degree-C stations
  // can read up to ~0.9°F off, so don't rule a bracket out on a rounding artefact.
  let bound = null, extreme = null;
  if (obs && obs.length) {
    const vals = obs.map((p) => p[1]);
    extreme = kind === "high" ? Math.max(...vals) : Math.min(...vals);
    bound = kind === "high" ? Math.floor(extreme - 0.4) : Math.ceil(extreme + 0.4);
  }
  const p = pmf(c.mu, c.sigma, kind === "high" ? bound : null, kind === "low" ? bound : null);
  const brackets = c.brackets.map((b) => {
    const m = byT[b.ticker] || {};
    const bid = cents(m, "yes_bid"), ask = cents(m, "yes_ask");
    let fair = 0;
    for (const k in p) if (inB(+k, b.lo, b.hi)) fair += p[k];
    const out = kind === "high" ? b.hi != null && bound != null && b.hi < bound
      : b.lo != null && bound != null && b.lo > bound;
    return {
      ticker: b.ticker, bracket: b.bracket, bid: bid == null ? null : Math.round(bid), ask: ask == null ? null : Math.round(ask),
      market: bid == null ? null : Math.round(mid(bid, ask || 0) || 0), fair: Math.round(fair * 100), ruledOut: out,
      status: m.status || null, result: m.result || null, history: hist[b.ticker] || [],
    };
  });
  const data = {
    key, kind, station: c.station, targetDate: c.targetDate, windowStart: w.start, windowEnd: w.end,
    fetchedAt: Date.now(), observed: obs, extremeSoFar: extreme, bound, brackets,
    obsError: obs == null,
  };
  cache.set(ck, { at: Date.now(), data });
  return data;
}

module.exports = { live, pmf };
