// Local preview only: answers the live panel's Kalshi and api.weather.gov requests with
// made-up but plausible data, so the members desk can be tried offline. Never used on Vercel.
"use strict";
const fs = require("fs");
const path = require("path");

module.exports = function install() {
  const dir = process.env.DEWPOINT_MEMBERS_DATA || path.join(__dirname, "..", "site", "_members");
  const desk = () => JSON.parse(fs.readFileSync(path.join(dir, "desk.json"), "utf8"));
  const find = (ticker) => {
    for (const b of desk().boards) for (const c of b.cities) for (const x of c.brackets) if (x.ticker === ticker) return { c, b: x };
    return null;
  };
  const json = (o) => ({ ok: true, status: 200, json: async () => o });
  const wobble = (seed, i) => Math.sin(seed * 12.9898 + i * 0.7) * 6;
  global.fetch = async (url) => {
    const u = new URL(url);
    if (u.pathname.endsWith("/markets")) {
      const ev = u.searchParams.get("event_ticker");
      const markets = [];
      for (const b of desk().boards) for (const c of b.cities) for (const x of c.brackets)
        if (x.ticker.startsWith(ev + "-")) markets.push({ ticker: x.ticker, status: "active", yes_bid_dollars: String(Math.max(0, x.bid - 4) / 100), yes_ask_dollars: String(Math.min(100, x.ask + 3) / 100) });
      return json({ markets });
    }
    if (u.pathname.includes("/candlesticks")) {
      const t = u.pathname.split("/").slice(-2)[0], hit = find(t), s = +u.searchParams.get("start_ts"), e = +u.searchParams.get("end_ts");
      const out = [];
      for (let ts = s + 3600, i = 0; ts <= e; ts += 3600, i++) {
        const m = Math.max(1, Math.min(99, Math.round((hit ? hit.b.market : 30) + wobble(t.length, i))));
        out.push({ end_period_ts: ts, yes_bid: { close_dollars: String((m - 1) / 100) }, yes_ask: { close_dollars: String((m + 1) / 100) } });
      }
      return json({ candlesticks: out });
    }
    if (u.hostname === "api.weather.gov") {
      const st = u.pathname.split("/")[2], start = Date.parse(u.searchParams.get("start"));
      let mu = 55;
      for (const b of desk().boards) for (const c of b.cities) if (c.station === st && b.lead === 0 && b.kind === "high") mu = c.mu;
      const feats = [];
      for (let ts = start + 600e3; ts < Math.min(Date.now(), start + 86400e3); ts += 3600e3) {
        const h = (ts - start) / 3600e3, f = mu - 12 + 12 * Math.max(0, Math.sin(Math.PI * (h - 7) / 11)) + wobble(st.length, h) / 4;
        feats.push({ properties: { timestamp: new Date(ts).toISOString(), temperature: { value: (f - 32) * 5 / 9 } } });
      }
      return json({ features: feats });
    }
    throw new Error("live-mock: unexpected " + url);
  };
};
