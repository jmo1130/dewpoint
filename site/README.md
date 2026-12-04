# Dewpoint website

A plain static site: HTML, one stylesheet, one script, two JSON data files. No build step, no framework. Any static host serves it as is.

## Pages

| File | What it is |
|---|---|
| `index.html` | Landing page (markets-style variant): ticker tape, morning board, methods, pricing (Free, Core $29/mo or $290/yr, Founding $19/mo for the first 100), signup |
| `scorecard.html` | Public scorecard. Shows a "track record starts" panel until `scorecard.json` has graded days. Add `?sample=1` to preview it with sample data |
| `faq.html` | FAQ |
| `disclaimer.html` | Research, not financial advice |
| `terms.html`, `privacy.html` | Starter drafts. Have them reviewed before taking payment |
| `404.html` | Not-found page |
| `login.html`, `signup.html`, `forgot.html`, `reset.html` | Member accounts: sign in, create an account, forgot password, choose a new password |
| `members/` | Members area: `index.html` (today's desk, every city), `scorecard.html` (detailed scorecard + CSV), `archive.html` (every published board), `account.html` (plan, billing, password, delete) |
| `api/` | Vercel serverless functions behind the members area: `auth.js` (accounts) and `members.js` (members-only data). `api/_lib/` is shared code, not an endpoint |
| `_members/` | Members-only data written by the engine. Never served directly: only `api/members.js` reads it, after checking the sign-in |

## Go live

1. **Edit `assets/config.js`.** It is the only settings file.
   - `contactEmail`: your real address (also replace `desk@dewpoint.markets` in the HTML if you want it right with JavaScript off: `grep -rl dewpoint.markets .`).
   - `newsletter.provider` and `newsletter.publicationUrl`: after you create the Beehiiv or Substack publication, paste its URL, for example `https://dewpoint.beehiiv.com`. The site's signup forms send readers to `<publicationUrl>/subscribe?email=...` with their email filled in. Test one signup after you set it.
   - Leave `paidOpen: false` until the track record shows an edge. While it is false, the Core and Founding buttons collect waitlist signups (tagged `utm_campaign=core-waitlist` or `founding` on Beehiiv) instead of taking payment.
   - When you open Core: create three Stripe Payment Links (Core $29/month, Core $290/year, Founding $19/month limited to 100), paste them into `stripe`, set `paidOpen: true`, and update `foundingTaken` as seats sell.
   - `trackRecordStart`: the first day of graded forecasts.
2. **Deploy.** Vercel serves the `site/` folder of this repo (Root Directory `site`, framework "Other", no build command). Every push to `main`, including the daily engine commit, redeploys it.
3. **Domain.** Primary is `dewpoint.markets` (canonical URLs and `sitemap.xml` already use it). Point DNS at the host and turn on HTTPS. When you pick a fallback .com, add it to the same site and redirect it to dewpoint.markets: in Vercel's domain settings choose "Redirect to dewpoint.markets". Add the social handle to the footer once it's chosen.

## Data feed

`board.json` and `scorecard.json` in this folder are written by the forecast engine (`export_site()` in `dewpoint/engine.py`) and committed by the daily GitHub Action, which triggers a Vercel redeploy. Don't edit them by hand.

While `liveData` is `false` in `assets/config.js`, the site ignores them: the home page shows `board.sample.json` (labelled as a sample), the scorecard shows its "starts" panel, and `.vercelignore` keeps the two feed files out of the deploy. To go public with the track record, set `liveData: true` and delete `.vercelignore`.

Formats:

**`board.json`**: tomorrow's board.

```json
{ "sample": false, "forDate": "Tue Dec 8", "quotedAt": "11:50 a.m. ET",
  "cities": [ { "station": "KNYC", "city": "New York", "ourHigh": "45°", "note": "One-line read.",
    "brackets": [ { "bracket": "44–45°", "market": 28, "fair": 36 } ] } ] }
```

`market` is the yes price in cents, `fair` is our probability in percent. The ticker shows every bracket with an edge of 3 points or more.

**`scorecard.json`**: rolling grading. See `scorecard.sample.json` for a complete example. Key fields: `summary.gradedDays` (0 shows the "not started" panel), `summary.brier`, `summary.marketBrier`, `summary.skill` (1 − ours ÷ market), `cities[]`, `rolling[]` (date, brier, marketBrier), `reliability[]` (p, ours, market), `latestSettles`, and optional `csv` (a link to the full history). When `gradedDays` is above 0, the home page's hero strip switches to the live Brier numbers automatically.

## Preview locally

```
python3 -m http.server 8000
```

Then open http://localhost:8000. (Opening the files directly with file:// won't load the JSON data.)

## Members area

Members create an account with their email and a password, confirm the email, then sign in. Access to the members pages needs an **active Core subscription in Stripe on the same email**, or the email being on the comp list (`MEMBER_COMP_EMAILS`). Anyone can create an account; without a membership they only see their account page.

How it's built:

- **Passwords** are stored only as salted scrypt hashes. Sign-in is rate-limited (10 tries per email and 30 per IP every 15 minutes), and the wrong-password message never says whether an account exists.
- **Email verification** is required before the first sign-in (24-hour link). **Password reset** links work once, for 30 minutes, and signing in with the new password signs out every other device. Changing a password while signed in does the same.
- **Sessions** are a signed, HttpOnly, Secure cookie that lasts 30 days. Membership is re-checked with Stripe at least every 6 hours, so a cancelled subscription loses access within a few hours of ending.
- **Member data** (`_members/`) is bundled into the `api/members.js` function (`vercel.json` → `functions.includeFiles`), and `vercel.json` redirects any direct request for `/_members/...`. `.vercelignore` only hides the top-level public feed files, so `_members/` is still deployed to the function.
- **Billing** (card, invoices, cancel) is Stripe's hosted customer portal, opened from Account → Manage billing.
- **Live panels** on the same-day board come from `api/members?f=live`, which reads public Kalshi market data and api.weather.gov observations server-side (no keys), caches each city for 60 seconds, and re-prices our snapshot forecast for the temperature already observed. The re-pricing stays in `api/_lib/live.js` so it isn't shipped in public JavaScript.
- **Tracked positions** are stored in the member's own browser (localStorage); nothing about them reaches the server.
- Local preview with fake live data: add `DEWPOINT_LIVE_MOCK=1` to the `tools/members-dev.js` command.

### Turning it on (Vercel → dewpoint-site → Settings → Environment Variables)

| Variable | What it is | Needed |
|---|---|---|
| `SESSION_SECRET` | 64 random hex characters, e.g. from `openssl rand -hex 32`. Changing it signs everyone out | Yes |
| `KV_REST_API_URL`, `KV_REST_API_TOKEN` (or `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`) | Where accounts are stored. Added automatically when you connect **Upstash for Redis** from Vercel → Storage (free plan) | Yes |
| `RESEND_API_KEY` | Sends verification and reset emails. Create a free Resend account, add the domain `dewpoint.markets`, add the DNS records Resend lists in Vercel → Domains, then create an API key | Yes |
| `MAIL_FROM` | Optional. Defaults to `Dewpoint <desk@dewpoint.markets>` | No |
| `MEMBER_COMP_EMAILS` | Comma-separated emails with free access (you, testers, early members) | Optional |
| `STRIPE_SECRET_KEY` | A **restricted** Stripe key with Customers: Read, Subscriptions: Read, Customer portal: Write. Also switch on the customer portal in Stripe (Settings → Billing → Customer portal) and allow cancellation | When Core opens |

Until `SESSION_SECRET`, the account store and `RESEND_API_KEY` are set, the sign-in pages say accounts open with Core, and the API answers 503. Nothing in this charges anyone: paid signups still go through `paidOpen` and the Stripe Payment Links in `assets/config.js`, and the customer must pay with the same email they sign in with.

Vercel's Hobby plan is for non-commercial use, so move the project to Pro before taking payment.

### Local preview with accounts

```
DEWPOINT_DEV=1 SESSION_SECRET=$(openssl rand -hex 32) MEMBER_COMP_EMAILS=you@example.com SITE_URL=http://localhost:8787 node tools/members-dev.js
```

Accounts are kept in memory and emails are written to a log file in your temp folder (the path is in `tools/members-dev.js`), so you can click the verification and reset links. `DEWPOINT_DEV` must never be set on Vercel.
