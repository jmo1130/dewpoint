// Local preview of the site plus the members API, without Vercel.
//   DEWPOINT_DEV=1 SESSION_SECRET=$(openssl rand -hex 32) node tools/members-dev.js
// Accounts live in memory, and emails (verification, reset links) are appended to
// $DEWPOINT_DEV_MAIL (default: <tmp>/dewpoint-dev-mail.log) instead of being sent.
// MEMBER_COMP_EMAILS=you@example.com grants membership to that address.
"use strict";
const http = require("http");
const fs = require("fs");
const path = require("path");
if (process.env.DEWPOINT_DEV !== "1") { console.error("Set DEWPOINT_DEV=1"); process.exit(1); }
const ROOT = path.join(__dirname, "..", "site");
if (process.env.DEWPOINT_LIVE_MOCK === "1") require("./live-mock")(); // fake Kalshi + NWS for the live panels
process.chdir(ROOT);
const handlers = { "/api/auth": require(path.join(ROOT, "api/auth.js")), "/api/members": require(path.join(ROOT, "api/members.js")) };
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".txt": "text/plain", ".xml": "application/xml" };
const port = +process.env.PORT || 8787;

http.createServer((req, res) => {
  const u = new URL(req.url, "http://x");
  if (handlers[u.pathname]) return handlers[u.pathname](req, res);
  if (/^\/(_members|api)(\/|$)/.test(u.pathname)) { res.writeHead(303, { Location: "/members" }); return res.end(); } // mirrors vercel.json
  let p = path.normalize(decodeURIComponent(u.pathname)).replace(/^(\.\.[/\\])+/, "");
  const cands = [p, p + ".html", path.join(p, "index.html")].map((x) => path.join(ROOT, x));
  const file = cands.find((f) => f.startsWith(ROOT) && fs.existsSync(f) && fs.statSync(f).isFile());
  if (!file) { res.writeHead(404, { "Content-Type": TYPES[".html"] }); return res.end(fs.readFileSync(path.join(ROOT, "404.html"))); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
  fs.createReadStream(file).pipe(res);
}).listen(port, () => console.log(`Dewpoint dev preview on http://localhost:${port}`));
