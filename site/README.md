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
