// Members-only data. Every request checks the sign-in cookie and the membership behind it.
//   GET  /api/members?f=me                 who is signed in, plan, and whether the account is a member
//   GET  /api/members?f=desk               today's and tomorrow's board, every city
//   GET  /api/members?f=scores             detailed scorecard
//   GET  /api/members?f=archive            list of archived days
//   GET  /api/members?f=day&d=YYYY-MM-DD   one archived day
//   GET  /api/members?f=csv                graded history as CSV
//   GET  /api/members?f=fan                hourly forecast paths per city (latest run)
//   GET  /api/members?f=rain               rain desk: tomorrow's rain board, last settled board, edge by city
//   GET  /api/members?f=live&k=NYC&kind=high  today's prices through the day, observations so far,
//                                          and our probabilities re-priced for what's been observed
//   POST /api/members?f=portal             a Stripe customer-portal link (billing, cancel, invoices)
// The data files live in site/_members/, written by the engine. vercel.json bundles them
// into this function and redirects any direct request for them, so they are never public.
"use strict";
const fs = require("fs");
const path = require("path");
const L = require("./_lib/core");
const { live } = require("./_lib/live");

function dataDir() {
  if (L.DEV && process.env.DEWPOINT_MEMBERS_DATA) return process.env.DEWPOINT_MEMBERS_DATA;
  const tries = [path.join(process.cwd(), "_members"), path.join(__dirname, "..", "_members")];
  return tries.find((p) => fs.existsSync(p)) || tries[0];
}
function readData(rel) {
  try { return JSON.parse(fs.readFileSync(path.join(dataDir(), rel), "utf8")); }
  catch (e) { return null; }
}
function csvCell(v) {
  const s = v == null ? "" : String(v);
  return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}

module.exports = L.wrap(async (req, res) => {
  L.requireConfig();
  const q = L.query(req);
  const f = q.get("f") || "me";
  const me = await L.currentSession(req, res, { refresh: f === "me" && q.get("refresh") === "1" });
  if (!me) throw new L.HttpError(401, "Please sign in.", { signin: true });
  const m = me.member || {};

  if (f === "me") {
    return L.send(res, 200, {
      email: me.email, member: !!m.ok, source: m.source || null, plan: m.plan || null,
      status: m.status || null, renews: m.renews || null, endsAt: m.endsAt || null,
      billing: !!(m.customer && process.env.STRIPE_SECRET_KEY), since: me.user.created,
    });
  }
  if (f === "portal") {
    L.assertPost(req);
    if (!m.customer || !process.env.STRIPE_SECRET_KEY) throw new L.HttpError(404, "There's no billing account for this email yet.");
    const p = await L.stripe("billing_portal/sessions", {
      method: "POST",
      body: new URLSearchParams({ customer: m.customer, return_url: L.SITE_URL + "/members/account" }).toString(),
    });
    return L.send(res, 200, { url: p.url });
  }

  if (!m.ok) throw new L.HttpError(402, "This account doesn't have an active membership.", { member: false });

  let data;
  if (f === "desk") data = readData("desk.json");
  else if (f === "scores") data = readData("scores.json");
  else if (f === "archive") data = readData("archive/index.json");
  else if (f === "fan") data = readData("fan.json");
  else if (f === "rain") data = readData("rain.json");
  else if (f === "live") {
    const k = (q.get("k") || "").toUpperCase(), kind = q.get("kind") === "low" ? "low" : "high";
    if (!/^[A-Z]{2,4}$/.test(k)) throw new L.HttpError(400, "Bad city.");
    const desk = readData("desk.json");
    data = desk && await live(desk, k, kind);
  }
  else if (f === "day") {
    const d = q.get("d") || "";
    if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) throw new L.HttpError(400, "Bad date.");
    data = readData(`archive/${d}.json`);
  } else if (f === "csv") {
    const sc = readData("scores.json");
    const cols = ["date", "station", "city", "lead", "mu", "sigma", "high", "bracket", "pModel", "pMarket", "brier", "marketBrier", "paperPnl"];
    const head = ["date", "station", "city", "lead_days", "forecast_high", "spread", "settled_high", "settled_bracket",
      "dewpoint_p", "market_p", "dewpoint_brier", "market_brier", "paper_pnl_cents"];
    const lines = [head.join(",")].concat(((sc && sc.log) || []).map((r) => cols.map((c) => csvCell(r[c])).join(",")));
    res.statusCode = 200;
    res.setHeader("Content-Type", "text/csv; charset=utf-8");
    res.setHeader("Content-Disposition", 'attachment; filename="dewpoint-graded-history.csv"');
    res.setHeader("Cache-Control", "private, no-store");
    return res.end(lines.join("\n") + "\n");
  } else throw new L.HttpError(404, "Unknown feed.");

  if (!data) throw new L.HttpError(404, "Not published yet.");
  L.send(res, 200, data);
});
