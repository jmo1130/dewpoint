// Shared helpers for the Dewpoint members API. No npm dependencies: Node's own
// crypto plus fetch() to Upstash Redis (accounts), Resend (email) and Stripe (billing).
// Files under api/_lib are not deployed as endpoints.
"use strict";
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");

const env = process.env;
const DEV = env.DEWPOINT_DEV === "1"; // local preview only: in-memory accounts, emails written to a file
const SITE_URL = (env.SITE_URL || "https://dewpoint.markets").replace(/\/+$/, "");
const COOKIE = "dp_session";
const SESSION_DAYS = 30;
const RECHECK_MS = 6 * 3600 * 1000; // re-confirm membership with Stripe at most every 6 hours
const ACTIVE = new Set(["active", "trialing", "past_due"]);

class HttpError extends Error {
  constructor(status, message, extra) { super(message); this.status = status; this.extra = extra; }
}

/* ---------- configuration ---------- */
function missingConfig() {
  const miss = [];
  if (!env.SESSION_SECRET || env.SESSION_SECRET.length < 32) miss.push("SESSION_SECRET");
  if (!DEV) {
    if (!redisUrl()) miss.push("UPSTASH_REDIS_REST_URL");
    if (!redisToken()) miss.push("UPSTASH_REDIS_REST_TOKEN");
    if (!env.RESEND_API_KEY) miss.push("RESEND_API_KEY");
  }
  return miss;
}
function requireConfig() {
  const miss = missingConfig();
  if (miss.length) throw new HttpError(503, "The members area isn't switched on yet.", { missing: miss.length });
}

/* ---------- request / response ---------- */
function query(req) {
  return new URL(req.url, "http://x").searchParams;
}
async function body(req) {
  if (req.body && typeof req.body === "object") return req.body;
  if (typeof req.body === "string") { try { return JSON.parse(req.body); } catch (e) { return {}; } }
  const chunks = [];
  let size = 0;
  for await (const c of req) { size += c.length; if (size > 20000) throw new HttpError(413, "Too large."); chunks.push(c); }
  try { return JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}"); } catch (e) { return {}; }
}
function send(res, status, data, headers) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.setHeader("Cache-Control", "private, no-store");
  for (const [k, v] of Object.entries(headers || {})) res.setHeader(k, v);
  res.end(JSON.stringify(data));
}
function redirect(res, to, cookies) {
  res.statusCode = 303;
  if (cookies) res.setHeader("Set-Cookie", cookies);
  res.setHeader("Location", to);
  res.setHeader("Cache-Control", "no-store");
  res.end();
}
// State-changing requests must be same-origin JSON POSTs (blocks cross-site form posts).
function assertPost(req) {
  if (req.method !== "POST") throw new HttpError(405, "Use POST.");
  const ct = String(req.headers["content-type"] || "");
  if (!ct.startsWith("application/json")) throw new HttpError(415, "Send JSON.");
  const origin = req.headers.origin;
  if (origin && !DEV) {
    const host = req.headers["x-forwarded-host"] || req.headers.host;
    if (new URL(origin).host !== host) throw new HttpError(403, "Cross-site request refused.");
  }
}
function clientIp(req) {
  return String(req.headers["x-real-ip"] || req.headers["x-forwarded-for"] || "").split(",")[0].trim() || "unknown";
}
function wrap(fn) {
  return async (req, res) => {
    try { await fn(req, res); }
    catch (e) {
      if (e instanceof HttpError) return send(res, e.status, Object.assign({ error: e.message }, e.extra || {}));
      console.error(e);
      send(res, 500, { error: "Something went wrong. Please try again." });
    }
  };
}

/* ---------- cookies and signed tokens ---------- */
function b64u(buf) { return Buffer.from(buf).toString("base64url"); }
function hmac(data) { return crypto.createHmac("sha256", env.SESSION_SECRET).update(data).digest("base64url"); }
function sign(obj) { const p = b64u(JSON.stringify(obj)); return p + "." + hmac(p); }
function unsign(tok) {
  if (typeof tok !== "string" || tok.length > 4000) return null;
  const [p, s] = tok.split(".");
  if (!p || !s) return null;
  const good = Buffer.from(hmac(p)), got = Buffer.from(s);
  if (good.length !== got.length || !crypto.timingSafeEqual(good, got)) return null;
  try { return JSON.parse(Buffer.from(p, "base64url").toString("utf8")); } catch (e) { return null; }
}
function readCookie(req, name) {
  const raw = String(req.headers.cookie || "");
  for (const part of raw.split(";")) {
    const i = part.indexOf("=");
    if (i > 0 && part.slice(0, i).trim() === name) return decodeURIComponent(part.slice(i + 1).trim());
  }
  return null;
}
function sessionCookie(sess) {
  const secure = DEV ? "" : "; Secure";
  if (!sess) return `${COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0${secure}`;
  return `${COOKIE}=${encodeURIComponent(sign(sess))}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${SESSION_DAYS * 86400}${secure}`;
}

/* ---------- passwords (scrypt, per-user salt) ---------- */
const SCRYPT = { N: 16384, r: 8, p: 1, len: 64 };
function scrypt(pw, salt, o) {
  return new Promise((ok, bad) => crypto.scrypt(pw.normalize("NFKC"), salt, o.len,
    { N: o.N, r: o.r, p: o.p, maxmem: 64 * 1024 * 1024 }, (e, k) => (e ? bad(e) : ok(k))));
}
async function hashPassword(pw) {
  const salt = crypto.randomBytes(16);
  const key = await scrypt(pw, salt, SCRYPT);
  return ["scrypt", SCRYPT.N, SCRYPT.r, SCRYPT.p, b64u(salt), b64u(key)].join("$");
}
async function checkPassword(pw, stored) {
  const parts = String(stored || "").split("$");
  if (parts.length !== 6 || parts[0] !== "scrypt") return false;
  const o = { N: +parts[1], r: +parts[2], p: +parts[3], len: Buffer.from(parts[5], "base64url").length };
  const key = await scrypt(pw, Buffer.from(parts[4], "base64url"), o);
  const want = Buffer.from(parts[5], "base64url");
  return key.length === want.length && crypto.timingSafeEqual(key, want);
}
// Burns comparable time when the account doesn't exist, so timing doesn't reveal which emails have accounts.
const DUMMY_HASH = "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA$" + b64u(Buffer.alloc(64));
function passwordProblem(pw, email) {
  if (typeof pw !== "string" || pw.length < 12) return "Use at least 12 characters.";
  if (pw.length > 200) return "Use 200 characters or fewer.";
  if (pw.toLowerCase().includes(email.split("@")[0].toLowerCase()) && email.split("@")[0].length >= 4) return "Don't include your email name in the password.";
  if (/^(.)\1+$/.test(pw)) return "Pick something less repetitive.";
  return null;
}
function normEmail(e) {
  const s = String(e || "").trim().toLowerCase();
  if (s.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(s)) return null;
  return s;
}

/* ---------- storage: Upstash Redis over REST (or an in-memory map in DEV) ---------- */
function redisUrl() { return env.UPSTASH_REDIS_REST_URL || env.KV_REST_API_URL; }
function redisToken() { return env.UPSTASH_REDIS_REST_TOKEN || env.KV_REST_API_TOKEN; }
const mem = new Map(); // DEV only
async function redis(cmd) {
  if (DEV && !redisUrl()) return devRedis(cmd);
  const r = await fetch(redisUrl(), {
    method: "POST",
    headers: { Authorization: `Bearer ${redisToken()}`, "Content-Type": "application/json" },
    body: JSON.stringify(cmd),
  });
  const j = await r.json();
  if (j.error) throw new Error("redis: " + j.error);
  return j.result;
}
function devRedis([op, k, v, ...rest]) {
  const now = Date.now();
  const live = (key) => { const e = mem.get(key); if (e && e.exp && e.exp < now) { mem.delete(key); return null; } return e || null; };
  const ttl = () => { const i = rest.indexOf("EX"); return i >= 0 ? now + rest[i + 1] * 1000 : 0; };
  switch (op) {
    case "GET": { const e = live(k); return e ? e.v : null; }
    case "GETDEL": { const e = live(k); mem.delete(k); return e ? e.v : null; }
    case "SET": {
      if (rest.includes("NX") && live(k)) return null;
      mem.set(k, { v: String(v), exp: ttl() }); return "OK";
    }
    case "DEL": return mem.delete(k) ? 1 : 0;
    case "INCR": { const e = live(k); const n = (e ? +e.v : 0) + 1; mem.set(k, { v: String(n), exp: e ? e.exp : 0 }); return n; }
    case "EXPIRE": { const e = live(k); if (e) e.exp = now + v * 1000; return e ? 1 : 0; }
    default: throw new Error("dev redis: unsupported " + op);
  }
}
async function getUser(email) {
  const raw = await redis(["GET", "user:" + email]);
  return raw ? JSON.parse(raw) : null;
}
async function putUser(u, onlyIfNew) {
  const cmd = ["SET", "user:" + u.email, JSON.stringify(u)];
  if (onlyIfNew) cmd.push("NX");
  return (await redis(cmd)) === "OK";
}
// One-time tokens (email verification, password reset). The raw token goes in the email;
// only its SHA-256 is stored, and it is deleted the moment it is used.
async function makeToken(kind, email, ttlSec) {
  const raw = b64u(crypto.randomBytes(32));
  const key = `tok:${kind}:` + crypto.createHash("sha256").update(raw).digest("base64url");
  await redis(["SET", key, email, "EX", ttlSec]);
  return raw;
}
function tokenKey(kind, raw) {
  if (typeof raw !== "string" || raw.length < 20 || raw.length > 100) return null;
  return `tok:${kind}:` + crypto.createHash("sha256").update(raw).digest("base64url");
}
async function useToken(kind, raw) {
  const key = tokenKey(kind, raw);
  return key ? redis(["GETDEL", key]) : null;
}
async function peekToken(kind, raw) {
  const key = tokenKey(kind, raw);
  return key ? redis(["GET", key]) : null;
}
async function deleteUser(email) {
  return redis(["DEL", "user:" + email]);
}
async function rateLimit(key, max, windowSec) {
  const k = "rl:" + key;
  const n = await redis(["INCR", k]);
  if (n === 1) await redis(["EXPIRE", k, windowSec]);
  if (n > max) throw new HttpError(429, "Too many attempts. Please wait a few minutes and try again.");
}

/* ---------- email (Resend) ---------- */
async function sendEmail(to, subject, text) {
  if (!env.RESEND_API_KEY) {
    if (!DEV) throw new Error("RESEND_API_KEY missing");
    const f = env.DEWPOINT_DEV_MAIL || path.join(require("os").tmpdir(), "dewpoint-dev-mail.log");
    fs.appendFileSync(f, JSON.stringify({ to, subject, text }) + "\n");
    return;
  }
  const r = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { Authorization: `Bearer ${env.RESEND_API_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      from: env.MAIL_FROM || "Dewpoint <desk@dewpoint.markets>",
      reply_to: env.MAIL_REPLY_TO || "desk@dewpoint.markets",
      to: [to], subject, text,
    }),
  });
  if (!r.ok) throw new Error("resend " + r.status + " " + (await r.text()).slice(0, 200));
}

/* ---------- membership: comp list or an active Stripe subscription ---------- */
function compList() {
  return new Set(String(env.MEMBER_COMP_EMAILS || "").split(/[,\s]+/).map((s) => s.trim().toLowerCase()).filter(Boolean));
}
async function stripe(pathAndQuery, opts) {
  const r = await fetch("https://api.stripe.com/v1/" + pathAndQuery, Object.assign({
    headers: { Authorization: `Bearer ${env.STRIPE_SECRET_KEY}`, "Content-Type": "application/x-www-form-urlencoded" },
  }, opts || {}));
  const j = await r.json();
  if (!r.ok) throw new Error("stripe " + r.status + " " + ((j.error && j.error.message) || ""));
  return j;
}
const PLAN_NAMES = { core_monthly: "Core, monthly", core_annual: "Core, annual", core_founding_monthly: "Founding, monthly" };
async function membership(email) {
  if (compList().has(email)) return { ok: true, source: "comp", plan: "Complimentary" };
  if (!env.STRIPE_SECRET_KEY) return { ok: false, source: null, plan: null };
  const custs = await stripe("customers?limit=10&email=" + encodeURIComponent(email));
  for (const c of custs.data) {
    const subs = await stripe(`subscriptions?limit=10&status=all&customer=${encodeURIComponent(c.id)}`);
    for (const s of subs.data) {
      if (!ACTIVE.has(s.status)) continue;
      const price = s.items && s.items.data[0] && s.items.data[0].price;
      return {
        ok: true, source: "stripe", customer: c.id, status: s.status,
        plan: (price && (PLAN_NAMES[price.lookup_key] || price.nickname)) || "Core",
        renews: s.cancel_at_period_end ? null : s.current_period_end || (s.items.data[0] && s.items.data[0].current_period_end) || null,
        endsAt: s.cancel_at_period_end ? s.cancel_at || s.current_period_end || null : null,
      };
    }
  }
  return { ok: false, source: null, plan: null, customer: custs.data[0] ? custs.data[0].id : undefined };
}

/* ---------- sessions ---------- */
// Cookie holds: email, password version (bumped on reset, which signs out other sessions),
// and a cached membership result with the time it was last confirmed.
async function currentSession(req, res, { refresh } = {}) {
  const s = unsign(readCookie(req, COOKIE));
  if (!s || !s.e || !s.exp || s.exp < Date.now()) return null;
  const user = await getUser(s.e);
  if (!user || !user.verified || (user.pv || 0) !== s.pv) return null;
  if (refresh || !s.m || Date.now() - (s.mc || 0) > RECHECK_MS) {
    try { s.m = await membership(s.e); s.mc = Date.now(); } catch (e) { console.error(e); if (!s.m) s.m = { ok: false }; }
    if (res) res.setHeader("Set-Cookie", sessionCookie(s));
  }
  return { email: s.e, member: s.m, user, sess: s };
}
function newSession(user, m) {
  return { e: user.email, pv: user.pv || 0, m, mc: Date.now(), exp: Date.now() + SESSION_DAYS * 86400 * 1000 };
}

module.exports = {
  DEV, SITE_URL, HttpError, requireConfig, missingConfig, query, body, send, redirect, assertPost, clientIp, wrap,
  hashPassword, checkPassword, DUMMY_HASH, passwordProblem, normEmail,
  getUser, putUser, deleteUser, makeToken, useToken, peekToken, rateLimit, sendEmail,
  membership, stripe, currentSession, newSession, sessionCookie,
};
