/* Dewpoint members area. Every data call goes to /api/members, which checks the sign-in. */
(function () {
  "use strict";
  var page = document.body.getAttribute("data-members");
  if (!page) return;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var sg = function (d) { return (d > 0 ? "+" : d < 0 ? "−" : "±") + Math.abs(d); };
  var pct = function (p) { return p == null ? "–" : Math.round(p * 100) + "%"; };
  var num = function (x, d) { return x == null ? "–" : Number(x).toFixed(d == null ? 3 : d); };
  var dayLabel = function (iso) { return new Date(iso + "T12:00:00Z").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", timeZone: "UTC" }); };

  function api(f, extra, opts) {
    return fetch("/api/members?f=" + f + (extra || ""), Object.assign({ credentials: "same-origin" }, opts || {}))
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (r.status === 401) { location.href = "/login?next=" + encodeURIComponent(location.pathname); throw new Error("signin"); }
          if (r.status === 503) { gate("off"); throw new Error("off"); }
          if (r.status === 402) { gate("nomember"); throw new Error("nomember"); }
          if (!r.ok) { var e = new Error(j.error || "Error " + r.status); e.status = r.status; throw e; }
          return j;
        });
      });
  }
  function gate(which, text) {
    $$("[data-gate]").forEach(function (g) { g.hidden = g.getAttribute("data-gate") !== which; });
    var l = $("[data-loading]"); if (l) l.hidden = true;
    $("[data-content]").hidden = which !== "content";
    if (text) $("[data-gate-msg]").textContent = text;
  }
  function fail(e) {
    if (["signin", "off", "nomember"].indexOf(e.message) >= 0) return;
    gate("error", e.status === 404 ? "Nothing has been published here yet. The engine fills it in after its daily 11:00 a.m. ET run." : e.message);
  }

  /* Sign out (every members page) */
  var so = $("[data-signout]");
  if (so) so.addEventListener("click", function () {
    fetch("/api/auth?a=logout", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: "{}" })
      .finally(function () { location.href = "/login?m=signed-out"; });
  });

  /* ---------- shared: one city card ---------- */
  var KIND = { high: { word: "high", Word: "High", ext: "Max", pick: Math.max }, low: { word: "low", Word: "Low", ext: "Min", pick: Math.min } };
  var SERIES_COL = ["#2F6FB0", "#C77700", "#127A55"]; // validated categorical order (blue, orange, green)
  var NS = 'xmlns="http://www.w3.org/2000/svg"';
  function climateWindow(c) {
    // Kalshi daily highs and lows use the NWS climate day: local standard time, midnight to midnight.
    var p = c.targetDate.split("-").map(Number);
    var start = Date.UTC(p[0], p[1] - 1, p[2], -c.lst), end = start + 86400000;
    return { start: start, end: end };
  }
  function countdown(c) {
    var w = climateWindow(c), now = Date.now();
    var fmt = function (ms) { var h = Math.floor(ms / 3600000), m = Math.floor(ms % 3600000 / 60000); return (h ? h + "h " : "") + m + "m"; };
    if (now < w.start) return "Climate day starts in " + fmt(w.start - now);
    if (now < w.end) return "Climate day ends in " + fmt(w.end - now);
    return "Day over · settles next morning";
  }
  function repTemp(b) { return b.lo == null ? b.hi - 1 : b.hi == null ? b.lo + 1 : (b.lo + b.hi) / 2; }
  function marketCentre(c) {
    // Probability-weighted middle of the market's brackets: where the market thinks the day lands.
    var tot = 0, s = 0;
    c.brackets.forEach(function (b) { if (b.lo == null && b.hi == null) return; tot += b.market; s += b.market * repTemp(b); });
    return tot > 0 ? s / tot : null;
  }
  function boundsOf(b) {
    if (b.lo !== undefined || b.hi !== undefined) return b;
    var m = String(b.bracket).match(/-?\d+/g) || [];
    if (/^≤/.test(b.bracket)) return { lo: null, hi: +m[0] };
    if (/^≥/.test(b.bracket)) return { lo: +m[0], hi: null };
    return { lo: +m[0], hi: +m[1] };
  }
  function fanFor(c) {
    var f = state.fan && state.fan.cities && state.fan.cities[c.key];
    var d = f && f[c.targetDate];
    if (!d || !d.paths || !d.paths.length) return null;
    var shift = (d.shift || {})[c.kind || "high"] || 0;
    return { t0: Date.parse(d.t0), n: d.n, shift: shift, paths: d.paths,
      ext: ((c.kind === "low" ? d.lows : d.highs) || []).map(function (v) { return v + shift; }) };
  }
  function shareIn(vals, b) {
    if (!vals || !vals.length) return null;
    var n = vals.filter(function (v) { var k = Math.round(v); return (b.lo == null || k >= b.lo) && (b.hi == null || k <= b.hi); }).length;
    return { n: n, of: vals.length };
  }
  function ticks(lo, hi, step) { var t = []; for (var v = Math.ceil(lo / step) * step; v <= hi; v += step) t.push(v); return t; }

  /* Chart 1: the two distributions side by side, bracket by bracket. */
  function distChart(c, lv) {
    var W = 340, H = 118, P = 6, B = 22, n = c.brackets.length, bw = (W - 2 * P) / n;
    var rows = c.brackets.map(function (b, i) {
      var l = lv && lv.brackets[i];
      return { b: b, mkt: l && l.market != null ? l.market : b.market, fair: l ? l.fair : b.fair, out: l && l.ruledOut };
    });
    var max = Math.max.apply(null, rows.map(function (r) { return Math.max(r.mkt, r.fair); }).concat([10]));
    var y = function (v) { return H - B - v / max * (H - B - 14); };
    var s = '<line x1="' + P + '" x2="' + (W - P) + '" y1="' + (H - B) + '" y2="' + (H - B) + '" stroke="#CFE3EA"/>';
    rows.forEach(function (r, i) {
      var x = P + i * bw, w = Math.min(14, bw / 2 - 4), cx = x + bw / 2;
      var bar = function (bx, v, fill, lab) {
        var top = y(v), h = Math.max(H - B - top, v > 0 ? 2 : 0);
        return '<rect x="' + bx + '" y="' + (H - B - h) + '" width="' + w + '" height="' + h + '" rx="2" fill="' + fill + '"' + (r.out ? ' opacity=".25"' : "") +
          "><title>" + esc(r.b.bracket) + " · " + lab + "</title></rect>";
      };
      s += bar(cx - w - 1, r.mkt, "#8DA4AD", "market " + r.mkt + "¢") + bar(cx + 1, r.fair, "#127A55", "Dewpoint " + r.fair + "%");
      s += '<text x="' + cx + '" y="' + (H - 7) + '" font-size="10.5" text-anchor="middle" fill="' + (r.out ? "#9CB4BC" : "#2B3B42") + '"' + (r.out ? ' text-decoration="line-through"' : "") + ">" + esc(r.b.bracket.replace("°", "")) + "</text>";
    });
    return '<figure class="viz"><figcaption><span><i class="sw" style="background:#127A55"></i>Dewpoint %</span><span><i class="sw" style="background:#8DA4AD"></i>Market ¢</span>' +
      (lv ? "<span>live, " + new Date(lv.fetchedAt).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) + "</span>" : "<span>at the snapshot</span>") +
      '</figcaption><svg ' + NS + ' viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Dewpoint probability and market price for each bracket">' + s + "</svg></figure>";
  }

  /* Chart 2: where the individual forecasts sit, against the market's centre and the official forecast. */
  function spreadChart(c, fan) {
    var src = c.sources || [];
    var mc = marketCentre(c);
    var pts = src.concat([c.mu - 2 * c.sigma, c.mu + 2 * c.sigma]).concat(c.nws != null ? [c.nws] : []).concat(mc != null ? [mc] : []);
    var lo = Math.floor(Math.min.apply(null, pts)) - 1, hi = Math.ceil(Math.max.apply(null, pts)) + 1;
    var W = 340, H = 96, P = 12, x = function (v) { return P + (v - lo) / (hi - lo) * (W - 2 * P); };
    var s = "";
    // our 80% range
    s += '<rect x="' + x(c.mu - 1.28 * c.sigma) + '" y="30" width="' + (x(c.mu + 1.28 * c.sigma) - x(c.mu - 1.28 * c.sigma)) + '" height="22" rx="4" fill="#E3F4EC"><title>Dewpoint 80% range</title></rect>';
    s += '<line x1="' + x(c.mu) + '" x2="' + x(c.mu) + '" y1="26" y2="56" stroke="#127A55" stroke-width="2"/>';
    // ensemble members' daily extreme, as a light strip of ticks
    if (fan && fan.ext.length) fan.ext.forEach(function (v) { if (v >= lo && v <= hi) s += '<line x1="' + x(v) + '" x2="' + x(v) + '" y1="16" y2="24" stroke="#9CB4BC" stroke-width="1" opacity=".6"/>'; });
    src.forEach(function (v, i) { s += '<circle cx="' + x(v) + '" cy="' + (37 + (i % 3) * 4) + '" r="4" fill="#0F1E24" stroke="#fff" stroke-width="1.5"><title>One forecast: ' + v.toFixed(1) + "°</title></circle>"; });
    if (c.nws != null) s += '<path d="M' + x(c.nws) + " 58 l5 6 l-5 6 l-5 -6z\" fill=\"#2F6FB0\"><title>NWS forecast " + c.nws + "°</title></path>";
    if (mc != null) s += '<path d="M' + x(mc) + " 72 l-6 -9 h12z\" transform=\"translate(0,-2)\" fill=\"#C77700\"><title>Market centre " + mc.toFixed(1) + "°</title></path>";
    ticks(lo, hi, hi - lo > 14 ? 4 : 2).forEach(function (t) { s += '<text x="' + x(t) + '" y="' + (H - 4) + '" font-size="10" text-anchor="middle" fill="#4A5A61">' + t + "°</text>"; });
    return '<figure class="viz"><figcaption><span><i class="dot"></i>Individual forecasts (' + src.length + ")</span>" +
      (fan ? '<span><i class="tick"></i>' + fan.n + " ensemble members</span>" : "") +
      '<span><i class="sw" style="background:#E3F4EC;border:1px solid #127A55"></i>Our 80% range</span>' +
      (c.nws != null ? '<span><i class="dia"></i>NWS</span>' : "") + (mc != null ? '<span><i class="tri"></i>Market centre</span>' : "") +
      '</figcaption><svg ' + NS + ' viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Spread of forecasts for the ' + KIND[c.kind || "high"].word + '">' + s + "</svg></figure>";
  }

  /* Chart 3: the climate day hour by hour: forecast paths, what's been observed, the brackets in play. */
  function dayChart(c, fan, lv) {
    var W = 340, H = 180, PL = 30, PR = 8, PT = 8, PB = 20;
    var t0 = fan ? fan.t0 : climateWindow(c).start;
    var paths = fan ? fan.paths.map(function (p) { return p.map(function (v) { return v + fan.shift; }); }) : [];
    var obs = (lv && lv.observed) || [];
    var all = [].concat.apply([], paths).concat(obs.map(function (o) { return o[1]; })).concat([c.mu]);
    if (all.length < 2) return "";
    var lo = Math.floor(Math.min.apply(null, all)) - 1, hi = Math.ceil(Math.max.apply(null, all)) + 1;
    var x = function (h) { return PL + h / 24 * (W - PL - PR); }, y = function (v) { return PT + (hi - v) / (hi - lo) * (H - PT - PB); };
    var s = "";
    ticks(lo, hi, hi - lo > 24 ? 10 : 5).forEach(function (t) { s += '<line x1="' + PL + '" x2="' + (W - PR) + '" y1="' + y(t) + '" y2="' + y(t) + '" stroke="#EEF5F7"/><text x="' + (PL - 4) + '" y="' + (y(t) + 3) + '" font-size="10" text-anchor="end" fill="#4A5A61">' + t + "°</text>"; });
    [[0, "12a"], [6, "6a"], [12, "noon"], [18, "6p"], [24, "12a"]].forEach(function (t) { s += '<text x="' + x(t[0]) + '" y="' + (H - 5) + '" font-size="10" text-anchor="middle" fill="#4A5A61">' + t[1] + "</text>"; });
    // our favourite bracket as a band
    var top = c.brackets.reduce(function (a, b) { return b.fair > a.fair ? b : a; });
    var tb = boundsOf(top), blo = tb.lo == null ? lo : tb.lo - 0.5, bhi = tb.hi == null ? hi : tb.hi + 0.5;
    s += '<rect x="' + PL + '" y="' + y(Math.min(bhi, hi)) + '" width="' + (W - PL - PR) + '" height="' + Math.max(0, y(Math.max(blo, lo)) - y(Math.min(bhi, hi))) + '" fill="#E3F4EC"/>';
    s += '<text x="' + (W - PR - 2) + '" y="' + (y(Math.min(bhi, hi)) + 11) + '" font-size="10" text-anchor="end" fill="#0E6346">our favourite ' + esc(top.bracket) + "</text>";
    paths.forEach(function (p) { s += '<polyline fill="none" stroke="#8DA4AD" stroke-width="1" opacity=".35" points="' + p.map(function (v, h) { return x(h + 0.5) + "," + y(v).toFixed(1); }).join(" ") + '"/>'; });
    if (paths.length) {
      var med = paths[0].map(function (_, h) { var col = paths.map(function (p) { return p[h]; }).sort(function (a, b) { return a - b; }); return col[Math.floor(col.length / 2)]; });
      s += '<polyline fill="none" stroke="#2B3B42" stroke-width="1.5" stroke-dasharray="4 3" points="' + med.map(function (v, h) { return x(h + 0.5) + "," + y(v).toFixed(1); }).join(" ") + '"/>';
    }
    if (obs.length) {
      var hr = function (ts) { return (ts - t0) / 3600000; };
      s += '<polyline fill="none" stroke="#0F1E24" stroke-width="2" points="' + obs.map(function (o) { return x(hr(o[0])).toFixed(1) + "," + y(o[1]).toFixed(1); }).join(" ") + '"/>';
      var run = [], ext = null;
      obs.forEach(function (o) { ext = ext == null ? o[1] : KIND[c.kind || "high"].pick(ext, o[1]); run.push(x(hr(o[0])).toFixed(1) + "," + y(ext).toFixed(1)); });
      s += '<polyline fill="none" stroke="#C77700" stroke-width="2" stroke-dasharray="2 2" points="' + run.join(" ") + '"/>';
      var nowH = hr(Date.now());
      if (nowH > 0 && nowH < 24) s += '<line x1="' + x(nowH) + '" x2="' + x(nowH) + '" y1="' + PT + '" y2="' + (H - PB) + '" stroke="#C8372D" stroke-dasharray="3 3"/><text x="' + (x(nowH) + 3) + '" y="' + (PT + 9) + '" font-size="10" fill="#C8372D">now</text>';
    }
    return '<figure class="viz"><figcaption>' + (paths.length ? '<span><i class="ln" style="background:#8DA4AD"></i>Forecast paths (' + paths.length + ' shown)</span><span><i class="ln dash"></i>Middle path</span>' : "") +
      (obs.length ? '<span><i class="ln" style="background:#0F1E24"></i>Observed</span><span><i class="ln dash" style="border-color:#C77700"></i>Running ' + KIND[c.kind || "high"].word + "</span>" : "") +
      '</figcaption><svg ' + NS + ' viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Temperature through the climate day">' + s + "</svg></figure>";
  }

  /* Chart 4 (same day, live): market price through the day for the brackets that matter, against our fair value. */
  function priceChart(c, lv) {
    var pick = lv.brackets.map(function (b, i) { return { b: b, i: i, m: Math.max(b.market || 0, b.fair || 0) }; })
      .filter(function (r) { return r.b.history.length; }).sort(function (a, b) { return b.m - a.m; }).slice(0, 3).sort(function (a, b) { return a.i - b.i; });
    if (!pick.length) return "";
    var W = 340, H = 150, PL = 30, PR = 34, PT = 8, PB = 20;
    var ts = [].concat.apply([], pick.map(function (r) { return r.b.history.map(function (h) { return h[0]; }); }));
    var t0 = Math.min.apply(null, ts), t1 = Math.max(Math.max.apply(null, ts), lv.fetchedAt);
    var x = function (t) { return PL + (t - t0) / Math.max(t1 - t0, 1) * (W - PL - PR); }, y = function (v) { return PT + (100 - v) / 100 * (H - PT - PB); };
    var s = "";
    [0, 25, 50, 75, 100].forEach(function (t) { s += '<line x1="' + PL + '" x2="' + (W - PR) + '" y1="' + y(t) + '" y2="' + y(t) + '" stroke="#EEF5F7"/><text x="' + (PL - 4) + '" y="' + (y(t) + 3) + '" font-size="10" text-anchor="end" fill="#4A5A61">' + t + "¢</text>"; });
    var fmtT = function (t) { return new Date(t).toLocaleTimeString("en-US", { hour: "numeric" }); };
    s += '<text x="' + PL + '" y="' + (H - 5) + '" font-size="10" fill="#4A5A61">' + fmtT(t0) + '</text><text x="' + (W - PR) + '" y="' + (H - 5) + '" font-size="10" text-anchor="end" fill="#4A5A61">' + fmtT(t1) + "</text>";
    var leg = "", used = [];
    pick.forEach(function (r, k) {
      var col = SERIES_COL[k];
      s += '<polyline fill="none" stroke="' + col + '" stroke-width="2" points="' + r.b.history.map(function (h) { return x(h[0]).toFixed(1) + "," + y(h[1]).toFixed(1); }).join(" ") + '"/>';
      s += '<line x1="' + (W - PR + 3) + '" x2="' + (W - PR + 14) + '" y1="' + y(r.b.fair) + '" y2="' + y(r.b.fair) + '" stroke="' + col + '" stroke-width="3"><title>Our live fair ' + r.b.fair + "%</title></line>";
      var ly = y(r.b.fair) + 3;
      while (used.some(function (u) { return Math.abs(u - ly) < 10; })) ly -= 10; // keep labels apart
      used.push(ly);
      s += '<text x="' + (W - 2) + '" y="' + ly + '" font-size="9.5" text-anchor="end" fill="#2B3B42">' + r.b.fair + "%</text>";
      leg += '<span><i class="ln" style="background:' + col + '"></i>' + esc(r.b.bracket) + "</span>";
    });
    return '<figure class="viz"><figcaption>' + leg + "<span>ticks at right = our live fair %</span></figcaption><svg " + NS + ' viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Market price through the day">' + s + "</svg></figure>";
  }

  function card(c, opts) {
    opts = opts || {};
    var K = KIND[c.kind || "high"];
    var lv = opts.live && state.live[(c.kind || "high") + ":" + c.key];
    var fan = opts.fan ? fanFor(c) : null;
    var maxAbs = Math.max.apply(null, c.brackets.map(function (b) { return Math.abs(b.edge); }).concat([10]));
    var rows = c.brackets.map(function (b, i) {
      var l = lv && lv.brackets[i];
      var cls = [b.bracket === c.bestBracket && Math.abs(c.bestEdge) >= 5 ? "best" : "", b.won ? "won" : "", l && l.ruledOut ? "out" : ""].join(" ").trim();
      var w = Math.round(Math.abs(b.edge) / maxAbs * 34);
      var liveCols = lv ? '<td class="lv">' + (l && l.market != null ? l.market + "¢" : "–") + '</td><td class="lv">' + (l ? l.fair + "%" : "–") + "</td>" : "";
      var track = opts.track ? '<td class="trk"><button type="button" class="link" data-track="' + i + '" aria-label="Track ' + esc(b.bracket) + '">+</button></td>' : "";
      return '<tr class="' + cls + '"><td>' + esc(b.bracket) + (b.won ? " ✓" : "") + "</td><td>" + b.bid + "/" + b.ask +
        "</td><td>" + b.market + "¢</td><td>" + b.fair + '%</td><td class="' + (b.edge >= 5 ? "pos" : b.edge <= -5 ? "neg" : "") + '">' + sg(b.edge) +
        '<span class="bar" style="width:' + w + "px;background:" + (b.edge >= 0 ? "#127A55" : "#C8372D") + '"></span></td>' + liveCols + track + "</tr>";
    }).join("");
    var top = c.brackets.reduce(function (a, b) { return b.fair > a.fair ? b : a; });
    var topM = c.brackets.reduce(function (a, b) { return b.market > a.market ? b : a; });
    var vol = c.brackets.reduce(function (s, b) { return s + (b.volume || 0); }, 0);
    var mc = marketCentre(c);
    var chips = [];
    if (Math.abs(c.bestEdge) >= 5) chips.push('<span class="chip ' + (c.bestEdge > 0 ? "g" : "r") + '">' + (c.bestEdge > 0 ? "Priced below our fair value" : "Priced above our fair value") + ": " + esc(c.bestBracket) + " · " + sg(c.bestEdge) + " pts</span>");
    else chips.push('<span class="chip">Model and market agree</span>');
    if (top.bracket !== topM.bracket) chips.push('<span class="chip">Favourite differs: ours ' + esc(top.bracket) + ", market " + esc(topM.bracket) + "</span>");
    if (c.nws != null && mc != null && Math.abs(c.nws - mc) >= 2) chips.push('<span class="chip">NWS ' + c.nws + "° vs market " + mc.toFixed(0) + "°</span>");
    if (c.sigma >= 3) chips.push('<span class="chip">Wide spread ±' + num(c.sigma, 1) + "°</span>");
    if (lv && lv.extremeSoFar != null) chips.push('<span class="chip mono">' + K.Word + " so far " + Math.round(lv.extremeSoFar) + "°</span>");
    if (lv) { var outN = lv.brackets.filter(function (b) { return b.ruledOut; }).length; if (outN) chips.push('<span class="chip">' + outN + " bracket" + (outN > 1 ? "s" : "") + " already out</span>"); }
    if (c.settled != null) chips.push('<span class="chip mono">Settled ' + c.settled + "°</span>");
    var obs = c.obsMaxSoFar != null && opts.live ? "<dt>Observed " + K.word + " at the snapshot</dt><dd>" + Math.round(c.obsMaxSoFar) + "°</dd>" : "";
    var lo = Math.round(c.mu - 1.28 * c.sigma), hi = Math.round(c.mu + 1.28 * c.sigma);
    var srcs = c.sources || [];
    var sh = fan ? shareIn(fan.ext, boundsOf(top)) : null;
    var charts = "";
    if (opts.charts) {
      charts = '<div class="vizs">' + distChart(c, lv) + (srcs.length ? spreadChart(c, fan) : "") + (fan || (lv && lv.observed && lv.observed.length) ? dayChart(c, fan, lv) : "") +
        (lv ? priceChart(c, lv) : "") + (opts.live && !lv && state.liveState[(c.kind || "high") + ":" + c.key] === "err" ? '<p class="note">Live prices and observations are unavailable right now.</p>' : "") + "</div>";
    }
    return '<article class="card' + (Math.abs(c.bestEdge) >= 5 ? " has-edge" : "") + '" data-key="' + esc(c.key) + '">' +
      '<div class="card-top"><div><div class="stn">' + esc(c.station) + '</div><h3>' + esc(c.city) + '</h3><div class="sub">' + esc(c.name) + '</div></div>' +
      '<div class="hi"><div class="v">' + esc(c.ourHigh) + '</div><div class="s">our ' + K.word + " · ±" + num(c.sigma, 1) + "°</div></div></div>" +
      '<div class="chips">' + chips.join("") + "</div>" + charts +
      "<table><thead><tr><th>Bracket</th><th>Bid/Ask</th><th>Mid</th><th>Fair</th><th>Gap</th>" + (lv ? '<th class="lv">Now</th><th class="lv">Live fair</th>' : "") + (opts.track ? "<th></th>" : "") + "</tr></thead><tbody>" + rows + "</tbody></table>" +
      '<div class="trk-form" data-trk-form hidden></div>' +
      "<details><summary>Show the work</summary><div class=\"why\"><dl>" +
      "<dt>Forecast " + K.word + "</dt><dd>" + num(c.mu, 1) + "° ± " + num(c.sigma, 1) + "°</dd>" +
      "<dt>80% range</dt><dd>" + lo + "° to " + hi + "°</dd>" +
      "<dt>Our favourite</dt><dd>" + esc(top.bracket) + " at " + top.fair + "% (market " + top.market + "¢)</dd>" +
      "<dt>Market favourite</dt><dd>" + esc(topM.bracket) + " at " + topM.market + "¢ (ours " + topM.fair + "%)</dd>" +
      (mc != null ? "<dt>Market centre</dt><dd>" + mc.toFixed(1) + "° (" + sg(Math.round((c.mu - mc) * 10) / 10) + "° ours vs market)</dd>" : "") +
      (c.nws != null ? "<dt>NWS forecast</dt><dd>" + c.nws + "°" + (mc != null ? " (" + sg(Math.round((c.nws - mc) * 10) / 10) + "° vs market)" : "") + "</dd>" : "") +
      (srcs.length ? "<dt>Forecast spread</dt><dd>" + srcs.length + " forecasts from " + srcs[0].toFixed(1) + "° to " + srcs[srcs.length - 1].toFixed(1) + "°</dd>" : "") +
      (sh ? "<dt>Ensemble paths</dt><dd>" + sh.n + " of " + sh.of + " finish in " + esc(top.bracket) + "</dd>" : "") +
      obs +
      "<dt>Inputs blended</dt><dd>" + (c.nModels || "–") + " forecasts plus ensembles, station-calibrated</dd>" +
      "<dt>Settles on</dt><dd>" + esc(c.station) + " · NWS Daily Climate Report</dd>" +
      "<dt>Contracts traded</dt><dd>" + vol.toLocaleString() + "</dd>" +
      '</dl><a href="https://kalshi.com/markets/' + esc(String(c.series).toLowerCase()) + '" target="_blank" rel="noopener">Open ' + esc(c.series) + " on Kalshi ↗</a></div></details>" +
      '<div class="card-foot"><span>' + (opts.live ? countdown(c) : "Climate day " + dayLabel(c.targetDate)) + '</span><span class="mono">' + esc(c.series) + "</span></div></article>";
  }
  var state = { fan: null, live: {}, liveState: {} };

  /* ---------- the desk brief: today's board, read in plain words ---------- */
  function brief(board) {
    var K = KIND[board.kind || "high"], cs = board.cities, out = [];
    var gaps = cs.filter(function (c) { return Math.abs(c.bestEdge) >= 5; }).sort(function (a, b) { return Math.abs(b.bestEdge) - Math.abs(a.bestEdge); });
    if (gaps.length) out.push(["Biggest disagreements", gaps.slice(0, 3).map(function (c) {
      var b = c.brackets.filter(function (x) { return x.bracket === c.bestBracket; })[0];
      return "<b>" + esc(c.city) + "</b> " + esc(c.bestBracket) + ": market " + b.market + "¢, ours " + b.fair + "% (" + (c.bestEdge > 0 ? "we're higher" : "we're lower") + ")";
    }).join("; ") + "."]);
    else out.push(["Biggest disagreements", "None of 5 points or more. Model and market line up across the board."]);
    var fav = cs.filter(function (c) {
      var t = c.brackets.reduce(function (a, b) { return b.fair > a.fair ? b : a; }), m = c.brackets.reduce(function (a, b) { return b.market > a.market ? b : a; });
      return t.bracket !== m.bracket;
    });
    if (fav.length) out.push(["Different favourite", fav.length + " of " + cs.length + " cities: " + fav.slice(0, 6).map(function (c) { return esc(c.city); }).join(", ") + (fav.length > 6 ? " and more" : "") + "."]);
    var nws = cs.map(function (c) { var mc = marketCentre(c); return { c: c, d: c.nws != null && mc != null ? c.nws - mc : null }; })
      .filter(function (r) { return r.d != null && Math.abs(r.d) >= 2; }).sort(function (a, b) { return Math.abs(b.d) - Math.abs(a.d); });
    if (nws.length) out.push(["NWS vs market", nws.slice(0, 4).map(function (r) { return "<b>" + esc(r.c.city) + "</b> NWS " + r.c.nws + "°, market centre " + (r.c.nws - r.d).toFixed(0) + "°"; }).join("; ") + ". A gap like this is worth a look, not a signal on its own."]);
    var wide = cs.slice().sort(function (a, b) { return b.sigma - a.sigma; }).slice(0, 3);
    out.push(["Hardest calls", wide.map(function (c) { return "<b>" + esc(c.city) + "</b> ±" + num(c.sigma, 1) + "°"; }).join(", ") + ". The forecasts disagree most here, so every bracket is less certain."]);
    var tight = cs.slice().sort(function (a, b) { return a.sigma - b.sigma; }).slice(0, 3);
    out.push(["Most settled", tight.map(function (c) { return "<b>" + esc(c.city) + "</b> ±" + num(c.sigma, 1) + "°"; }).join(", ") + "."]);
    if (board.lead === 0) {
      var lv = cs.map(function (c) { return state.live[(board.kind || "high") + ":" + c.key]; }).filter(Boolean);
      if (lv.length) {
        var outB = lv.reduce(function (s, l) { return s + l.brackets.filter(function (b) { return b.ruledOut; }).length; }, 0);
        var moved = [];
        lv.forEach(function (l) {
          var c = cs.filter(function (x) { return x.key === l.key; })[0];
          l.brackets.forEach(function (b, i) { if (b.market != null && Math.abs(b.market - c.brackets[i].market) >= 15) moved.push("<b>" + esc(c.city) + "</b> " + esc(b.bracket) + " " + c.brackets[i].market + "→" + b.market + "¢"); });
        });
        out.push(["Since the snapshot", outB + " bracket" + (outB === 1 ? " is" : "s are") + " already ruled out by the observed " + K.word + "s" + (moved.length ? ". Big moves: " + moved.slice(0, 4).join("; ") : ". No bracket has moved 15¢ or more") + "."]);
      }
    }
    return out.map(function (r) { return "<li><span>" + r[0] + "</span><p>" + r[1] + "</p></li>"; }).join("");
  }

  /* ---------- tracked positions (kept in this browser only) ---------- */
  var POS_KEY = "dp_positions_v1";
  function positions() { try { return JSON.parse(localStorage.getItem(POS_KEY) || "[]"); } catch (e) { return []; } }
  function savePositions(p) { try { localStorage.setItem(POS_KEY, JSON.stringify(p)); } catch (e) {} }
  function markFor(p) {
    var l = state.live[p.kind + ":" + p.key];
    var lb = l && l.targetDate === p.targetDate && l.brackets.filter(function (b) { return b.ticker === p.ticker; })[0];
    if (lb && lb.market != null) return { v: lb.market, live: true, out: lb.ruledOut };
    var hit = null;
    ((state.desk && state.desk.boards) || []).forEach(function (bd) { bd.cities.forEach(function (c) { c.brackets.forEach(function (b) { if (b.ticker === p.ticker) hit = b.market; }); }); });
    return hit == null ? null : { v: hit, live: false };
  }
  function drawPositions() {
    var el = $("[data-positions]"); if (!el) return;
    var ps = positions();
    el.hidden = !ps.length;
    if (!ps.length) return;
    var tot = 0;
    var rows = ps.map(function (p, i) {
      var m = markFor(p), yes = p.side === "yes";
      var markYes = m ? m.v : null, val = markYes == null ? null : (yes ? markYes : 100 - markYes);
      var pnl = val == null ? null : (val - p.price) * p.qty; if (pnl != null) tot += pnl;
      return "<tr><td>" + esc(p.city) + ' <span class="note mono">' + esc(p.station) + "</span></td><td>" + dayLabel(p.targetDate) + "</td><td>" + esc(p.bracket) + " " + KIND[p.kind].word +
        "</td><td>" + (yes ? "Yes" : "No") + '</td><td class="r num">' + p.qty + " @ " + p.price + '¢</td><td class="r num">' + (val == null ? "–" : val + "¢" + (m.live ? " live" : "")) +
        '</td><td class="r num ' + (pnl > 0 ? "pos" : pnl < 0 ? "neg" : "") + '">' + (pnl == null ? "–" : (pnl > 0 ? "+" : "") + "$" + (pnl / 100).toFixed(2)) + (m && m.out ? (yes ? " · bracket out" : " · bracket out (No wins)") : "") +
        '</td><td><button type="button" class="link" data-pos-del="' + i + '">Remove</button></td></tr>';
    }).join("");
    $("tbody", el).innerHTML = rows;
    $("[data-pos-total]", el).textContent = (tot > 0 ? "+" : "") + "$" + (tot / 100).toFixed(2);
  }
  function openTrackForm(cardEl, c, i) {
    var b = c.brackets[i], f = $("[data-trk-form]", cardEl);
    f.hidden = false;
    f.innerHTML = '<form><strong>Track ' + esc(c.city) + " " + esc(b.bracket) + '</strong><label>Side <select name="side"><option value="yes">Yes</option><option value="no">No</option></select></label>' +
      '<label>Contracts <input name="qty" type="number" min="1" max="100000" value="10" required></label><label>Price ¢ <input name="price" type="number" min="1" max="99" value="' + Math.min(99, Math.max(1, b.ask || b.market)) + '" required></label>' +
      '<button class="btn btn-solid" type="submit">Add</button><button class="link" type="button" data-trk-cancel>Cancel</button><span class="note">Saved in this browser only. Dewpoint doesn\'t place or see trades.</span></form>';
    var form = $("form", f);
    form.side.addEventListener("change", function () { form.price.value = form.side.value === "yes" ? Math.max(1, b.ask || b.market) : Math.max(1, 100 - (b.bid || b.market)); });
    $("[data-trk-cancel]", f).addEventListener("click", function () { f.hidden = true; });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var ps = positions();
      ps.push({ key: c.key, kind: c.kind || "high", city: c.city, station: c.station, targetDate: c.targetDate, ticker: b.ticker, bracket: b.bracket,
        side: form.side.value, qty: Math.max(1, Math.round(+form.qty.value)), price: Math.min(99, Math.max(1, Math.round(+form.price.value))), at: Date.now() });
      savePositions(ps); f.hidden = true; drawPositions();
    });
  }

  /* ---------- who's signed in (header) ---------- */
  var mePromise = api("me").then(function (me) {
    var w = $("[data-who]"); if (w) w.textContent = me.email;
    return me;
  });

  /* ---------- Today's desk ---------- */
  if (page === "desk") {
    var ds = { kind: "high", lead: null, filter: "all", sort: "edge", q: "" };
    var desk;
    var boardNow = function () {
      return desk.boards.filter(function (b) { return (b.kind || "high") === ds.kind && b.lead === ds.lead; })[0]
        || desk.boards.filter(function (b) { return (b.kind || "high") === ds.kind; })[0] || desk.boards[0];
    };
    var render = function () {
      var board = boardNow(), K = KIND[board.kind || "high"], live = board.lead === 0;
      $("[data-desk-title]").textContent = "Daily " + K.word + "s · " + board.forDateLabel;
      $("[data-desk-sub]").textContent = board.label + " forecast · quoted at " + desk.quotedAt + " on " + dayLabel(desk.runTs.slice(0, 10)) + " · " + board.cities.length + " cities" + (live ? " · prices and observations refresh every 5 minutes" : "");
      var gaps = board.cities.filter(function (c) { return Math.abs(c.bestEdge) >= 5; });
      var big = board.cities.slice().sort(function (a, b) { return Math.abs(b.bestEdge) - Math.abs(a.bestEdge); })[0];
      var nLive = board.cities.filter(function (c) { return state.live[(board.kind || "high") + ":" + c.key]; }).length;
      $("[data-desk-strip]").innerHTML =
        '<div><div class="l">Snapshot</div><div class="v">' + esc(desk.quotedAt) + "</div></div>" +
        '<div><div class="l">Cities priced</div><div class="v">' + board.cities.length + "</div></div>" +
        '<div><div class="l">Gaps of 5+ pts</div><div class="v">' + gaps.length + "</div></div>" +
        '<div><div class="l">Largest gap</div><div class="v">' + (big ? esc(big.station) + " " + sg(big.bestEdge) : "–") + "</div></div>" +
        (live ? '<div><div class="l">Live</div><div class="v">' + nLive + "/" + board.cities.length + "</div></div>" : "");
      $("[data-brief]").innerHTML = brief(board);
      var q = ds.q.toLowerCase();
      var list = board.cities.filter(function (c) {
        if (ds.filter === "edge" && Math.abs(c.bestEdge) < 5) return false;
        if (ds.filter === "agree" && Math.abs(c.bestEdge) >= 5) return false;
        return !q || (c.city + " " + c.station + " " + c.name + " " + c.series).toLowerCase().indexOf(q) >= 0;
      });
      var vol = function (c) { return c.brackets.reduce(function (s, b) { return s + (b.volume || 0); }, 0); };
      list.sort(ds.sort === "city" ? function (a, b) { return a.city.localeCompare(b.city); }
        : ds.sort === "vol" ? function (a, b) { return vol(b) - vol(a); }
        : ds.sort === "spread" ? function (a, b) { return b.sigma - a.sigma; }
        : function (a, b) { return Math.abs(b.bestEdge) - Math.abs(a.bestEdge); });
      var open = $$("[data-cards] details[open]").map(function (d) { return d.closest(".card").getAttribute("data-key"); });
      $("[data-cards]").innerHTML = list.length ? list.map(function (c) { return card(c, { live: live, fan: true, charts: true, track: true }); }).join("")
        : '<p class="note">No cities match.</p>';
      open.forEach(function (k) { var d = $('[data-cards] .card[data-key="' + k + '"] details'); if (d) d.open = true; });
      drawPositions();
    };
    var safeRender = function () { if (!document.querySelector("[data-trk-form]:not([hidden])")) render(); };
    var liveTimer = null;
    var loadLive = function () {
      var board = boardNow();
      if (board.lead !== 0) return;
      var kind = board.kind || "high", keys = board.cities.map(function (c) { return c.key; }), i = 0;
      var next = function () {
        if (i >= keys.length) return Promise.resolve();
        var k = keys[i++];
        return api("live", "&k=" + k + "&kind=" + kind).then(function (l) { state.live[kind + ":" + k] = l; state.liveState[kind + ":" + k] = "ok"; },
          function (e) { if (["signin", "off", "nomember"].indexOf(e.message) >= 0) throw e; state.liveState[kind + ":" + k] = "err"; }).then(next);
      };
      return Promise.all([next(), next(), next()]).then(safeRender).catch(function () {});
    };
    Promise.all([mePromise, api("desk"), api("fan").catch(function () { return null; })]).then(function (r) {
      desk = r[1]; state.desk = desk; state.fan = r[2];
      if (!desk.boards || !desk.boards.length) throw Object.assign(new Error(""), { status: 404 });
      ds.lead = desk.boards[0].lead;
      var kinds = desk.boards.map(function (b) { return b.kind || "high"; }).filter(function (k, i, a) { return a.indexOf(k) === i; });
      var kseg = $("[data-kind-seg]");
      kseg.hidden = kinds.length < 2;
      kseg.innerHTML = kinds.map(function (k) { return '<button type="button" data-v="' + k + '" aria-pressed="' + (k === ds.kind) + '">Daily ' + KIND[k].word + "s</button>"; }).join("");
      var seg = $("[data-day-seg]");
      var drawDays = function () {
        seg.innerHTML = desk.boards.filter(function (b) { return (b.kind || "high") === ds.kind; }).map(function (b) {
          return '<button type="button" data-v="' + b.lead + '" aria-pressed="' + (b.lead === ds.lead) + '">' + esc(b.label) + " · " + esc(b.forDateLabel) + "</button>";
        }).join("");
      };
      drawDays();
      kseg.addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b) return;
        ds.kind = b.getAttribute("data-v");
        $$("button", kseg).forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
        drawDays(); render(); loadLive();
      });
      seg.addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b) return;
        ds.lead = +b.getAttribute("data-v");
        $$("button", seg).forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
        render(); loadLive();
      });
      $("[data-filter]").addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b) return;
        ds.filter = b.getAttribute("data-v");
        $$("[data-filter] button").forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
        render();
      });
      $("[data-sort]").addEventListener("change", function (e) { ds.sort = e.target.value; render(); });
      $("[data-q]").addEventListener("input", function (e) { ds.q = e.target.value; render(); });
      $("[data-cards]").addEventListener("click", function (e) {
        var t = e.target.closest("[data-track]"); if (!t) return;
        var el = t.closest(".card"), key = el.getAttribute("data-key");
        var c = boardNow().cities.filter(function (x) { return x.key === key; })[0];
        if (c) openTrackForm(el, c, +t.getAttribute("data-track"));
      });
      $("[data-positions]").addEventListener("click", function (e) {
        var t = e.target.closest("[data-pos-del]"); if (!t) return;
        var ps = positions(); ps.splice(+t.getAttribute("data-pos-del"), 1); savePositions(ps); drawPositions();
      });
      gate("content");
      render();
      loadLive();
      setInterval(safeRender, 60000); // countdowns
      liveTimer = setInterval(loadLive, 5 * 60000);
    }).catch(fail);
  }

  /* ---------- Scorecard ---------- */
  if (page === "scorecard") {
    Promise.all([mePromise, api("scores")]).then(function (r) {
      var sc = r[1];
      gate("content");
      if (!sc.log || !sc.log.length) { $("[data-sc-none]").hidden = false; $("[data-sc-body]").hidden = true; return; }
      $("[data-sc-range]").textContent = "Graded " + dayLabel(sc.from) + " to " + dayLabel(sc.to) + " · updated " + sc.updated;
      var sel = $("[data-sc-city]");
      sel.innerHTML += sc.cities.map(function (c) { return '<option value="' + esc(c.key) + '">' + esc(c.city) + " (" + esc(c.station) + ")</option>"; }).join("");
      var lead = "1";
      var draw = function () {
        var a = sc.leads[lead];
        $("[data-kpis]").innerHTML = !a ? '<p class="note">No graded forecasts at this lead yet.</p>' : [
          ["Days graded", a.days, "city-days at this lead"],
          ["Brier", num(a.brier), "market " + num(a.marketBrier) + " · lower is better"],
          ["Skill vs market", a.skill == null ? "–" : (a.skill > 0 ? "+" : "") + (a.skill * 100).toFixed(1) + "%", "1 − ours ÷ market"],
          ["Top-bracket hit", pct(a.topHit), "market " + pct(a.marketTopHit)],
          ["Mean abs. error", num(a.mae, 1) + "°", "forecast high vs settled"],
          ["Paper P&L", (a.paperPnl > 0 ? "+" : "") + a.paperPnl + "¢", a.trades + " paper trades at 5+ pts"]
        ].map(function (k) { return '<div class="kpi"><span class="l">' + k[0] + '</span><span class="v">' + k[1] + '</span><span class="s">' + k[2] + "</span></div>"; }).join("");
        $("[data-sc-cities]").innerHTML = sc.cities.filter(function (c) { return c.leads[lead]; }).map(function (c) {
          var x = c.leads[lead];
          var mine = sc.log.filter(function (r) { return String(r.lead) === lead && r.key === c.key; });
          var bias = mine.length ? mine.reduce(function (s, r) { return s + r.mu - r.high; }, 0) / mine.length : null;
          return "<tr><td>" + esc(c.city) + ' <span class="note mono">' + esc(c.station) + '</span></td><td class="r num">' + x.days + '</td><td class="r num">' + num(x.brier) +
            '</td><td class="r num">' + num(x.marketBrier) + '</td><td class="r num ' + (x.skill > 0 ? "pos" : x.skill < 0 ? "neg" : "") + '">' + (x.skill == null ? "–" : (x.skill * 100).toFixed(1) + "%") +
            '</td><td class="r num">' + pct(x.topHit) + '</td><td class="r num">' + (bias == null ? "–" : (bias > 0 ? "+" : "") + bias.toFixed(1) + "°") + '</td><td class="r num">' + (x.paperPnl > 0 ? "+" : "") + x.paperPnl + "¢</td></tr>";
        }).join("");
        drawRel(sc.reliability[lead] || []);
        drawDaily();
        drawLog();
      };
      var byDay = function () {
        var d = {};
        sc.log.forEach(function (r) {
          if (String(r.lead) !== lead) return;
          var x = d[r.date] = d[r.date] || { date: r.date, n: 0, ours: 0, mkt: 0, bm: 0, bk: 0, err: 0, pnl: 0, hasTop: false };
          x.n++; x.bm += r.brier; x.bk += r.marketBrier; x.err += r.mu - r.high; x.pnl += r.paperPnl;
          if (r.ourTop != null) { x.hasTop = true; x.ours += r.ourTop ? 1 : 0; x.mkt += r.mktTop ? 1 : 0; }
        });
        return Object.keys(d).sort().map(function (k) { return d[k]; });
      };
      var drawDaily = function () {
        var days = byDay();
        $("[data-sc-days]").innerHTML = days.slice().reverse().map(function (x) {
          return "<tr><td>" + dayLabel(x.date) + '</td><td class="r num">' + x.n + '</td><td class="r num">' + (x.hasTop ? x.ours + "/" + x.n : "–") + '</td><td class="r num">' + (x.hasTop ? x.mkt + "/" + x.n : "–") +
            '</td><td class="r num ' + (x.bm < x.bk ? "pos" : "") + '">' + num(x.bm / x.n) + '</td><td class="r num">' + num(x.bk / x.n) + '</td><td class="r num">' + ((x.err / x.n) > 0 ? "+" : "") + (x.err / x.n).toFixed(1) + '°</td><td class="r num ' + (x.pnl > 0 ? "pos" : x.pnl < 0 ? "neg" : "") + '">' + (x.pnl > 0 ? "+" : "") + Math.round(x.pnl) + "¢</td></tr>";
        }).join("") || '<tr><td colspan="8" class="note">Nothing graded at this lead yet.</td></tr>';
        // trailing 7-day Brier
        var W = 540, H = 260, PL = 46, PR = 14, PT = 12, PB = 30, pts = days.map(function (x, i) {
          var win = days.filter(function (y) { return (Date.parse(x.date) - Date.parse(y.date)) / 864e5 >= 0 && (Date.parse(x.date) - Date.parse(y.date)) / 864e5 < 7; });
          var n = win.reduce(function (s, y) { return s + y.n; }, 0);
          return { date: x.date, m: win.reduce(function (s, y) { return s + y.bm; }, 0) / n, k: win.reduce(function (s, y) { return s + y.bk; }, 0) / n };
        });
        var maxY = Math.max.apply(null, pts.map(function (p) { return Math.max(p.m, p.k); }).concat([0.2])) * 1.1;
        var x = function (i) { return PL + (pts.length < 2 ? (W - PL - PR) / 2 : i / (pts.length - 1) * (W - PL - PR)); }, y = function (v) { return PT + (maxY - v) / maxY * (H - PT - PB); };
        var g = "";
        [0, maxY / 2, maxY].forEach(function (t) { g += '<line x1="' + PL + '" x2="' + (W - PR) + '" y1="' + y(t) + '" y2="' + y(t) + '" stroke="#EEF5F7"/><text x="' + (PL - 6) + '" y="' + (y(t) + 4) + '" font-size="12" text-anchor="end" fill="#4A5A61">' + t.toFixed(2) + "</text>"; });
        [["m", "#127A55", "Dewpoint"], ["k", "#C8372D", "Market"]].forEach(function (s) {
          g += '<polyline fill="none" stroke="' + s[1] + '" stroke-width="2" points="' + pts.map(function (p, i) { return x(i) + "," + y(p[s[0]]); }).join(" ") + '"/>';
          pts.forEach(function (p, i) { g += '<circle cx="' + x(i) + '" cy="' + y(p[s[0]]) + '" r="4" fill="' + s[1] + '" stroke="#fff" stroke-width="2"><title>' + s[2] + " " + dayLabel(p.date) + ": " + p[s[0]].toFixed(3) + "</title></circle>"; });
        });
        if (pts.length) { g += '<text x="' + x(0) + '" y="' + (H - 8) + '" font-size="12" fill="#4A5A61">' + dayLabel(pts[0].date) + '</text><text x="' + x(pts.length - 1) + '" y="' + (H - 8) + '" font-size="12" text-anchor="end" fill="#4A5A61">' + dayLabel(pts[pts.length - 1].date) + "</text>"; }
        $("[data-sc-trend]").innerHTML = g;
        // error histogram
        var errs = sc.log.filter(function (r) { return String(r.lead) === lead; }).map(function (r) { return r.mu - r.high; });
        var bins = {}, lo = -6, hi = 6;
        errs.forEach(function (e) { var b = Math.max(lo, Math.min(hi, Math.round(e))); bins[b] = (bins[b] || 0) + 1; });
        var maxN = Math.max.apply(null, Object.keys(bins).map(function (k) { return bins[k]; }).concat([1]));
        var bw = (W - PL - PR) / (hi - lo + 1), h = "";
        for (var b = lo; b <= hi; b++) {
          var n = bins[b] || 0, bh = n / maxN * (H - PT - PB), bx = PL + (b - lo) * bw;
          h += '<rect x="' + (bx + 1) + '" y="' + (H - PB - bh) + '" width="' + (bw - 2) + '" height="' + bh + '" rx="2" fill="' + (b === 0 ? "#127A55" : "#8DA4AD") + '"><title>' + (b > 0 ? "+" : "") + b + "°" + (b === lo || b === hi ? " or beyond" : "") + ": " + n + "</title></rect>";
          h += '<text x="' + (bx + bw / 2) + '" y="' + (H - 12) + '" font-size="11" text-anchor="middle" fill="#4A5A61">' + (b > 0 ? "+" : "") + b + "</text>";
          if (n) h += '<text x="' + (bx + bw / 2) + '" y="' + (H - PB - bh - 4) + '" font-size="11" text-anchor="middle" fill="#2B3B42">' + n + "</text>";
        }
        $("[data-sc-err]").innerHTML = h;
        if (errs.length) {
          var mean = errs.reduce(function (s, e) { return s + e; }, 0) / errs.length, mae = errs.reduce(function (s, e) { return s + Math.abs(e); }, 0) / errs.length;
          var w1 = errs.filter(function (e) { return Math.abs(e) <= 1; }).length;
          $("[data-sc-err-note]").textContent = "Our forecast minus the settled value, in °F, over " + errs.length + " city-days. Average " + (mean > 0 ? "+" : "") + mean.toFixed(1) + "° (" + (mean > 0 ? "warm" : "cold") + "), mean miss " + mae.toFixed(1) + "°, within 1° on " + Math.round(w1 / errs.length * 100) + "% of days.";
        }
      };
      var drawLog = function () {
        var city = sel.value;
        var rows = sc.log.filter(function (r) { return String(r.lead) === lead && (!city || r.key === city); }).slice(0, 400);
        $("[data-sc-log]").innerHTML = rows.map(function (r) {
          return "<tr><td>" + dayLabel(r.date) + "</td><td>" + esc(r.city) + '</td><td class="r num">' + num(r.mu, 1) + "° ±" + num(r.sigma, 1) +
            '</td><td class="r num">' + r.high + '°</td><td class="num">' + esc(r.bracket) + '</td><td class="r">' + (r.ourTop == null ? "–" : r.ourTop ? "✓" : "") + '</td><td class="r num ' + (r.pModel > r.pMarket ? "pos" : "") + '">' + pct(r.pModel) +
            '</td><td class="r num">' + pct(r.pMarket) + '</td><td class="r num">' + num(r.brier) + '</td><td class="r num">' + num(r.marketBrier) +
            '</td><td class="r num ' + (r.paperPnl > 0 ? "pos" : r.paperPnl < 0 ? "neg" : "") + '">' + (r.paperPnl > 0 ? "+" : "") + Math.round(r.paperPnl) + "¢</td></tr>";
        }).join("") || '<tr><td colspan="11" class="note">Nothing graded for this filter yet.</td></tr>';
      };
      var drawRel = function (rel) {
        var W = 540, H = 400, P = 44, sx = function (v) { return P + v * (W - P - 16); }, sy = function (v) { return H - P - v * (H - P - 16); };
        var s = '<line x1="' + sx(0) + '" y1="' + sy(0) + '" x2="' + sx(1) + '" y2="' + sy(1) + '" stroke="#9CC6D4" stroke-dasharray="4 4"/>';
        for (var i = 0; i <= 10; i += 2) {
          s += '<text x="' + sx(i / 10) + '" y="' + (H - P + 18) + '" font-size="12" text-anchor="middle" fill="#4A5A61">' + i * 10 + "%</text>";
          s += '<text x="' + (P - 8) + '" y="' + (sy(i / 10) + 4) + '" font-size="12" text-anchor="end" fill="#4A5A61">' + i * 10 + "%</text>";
        }
        s += '<line x1="' + sx(0) + '" y1="' + sy(0) + '" x2="' + sx(1) + '" y2="' + sy(0) + '" stroke="#CFE3EA"/><line x1="' + sx(0) + '" y1="' + sy(0) + '" x2="' + sx(0) + '" y2="' + sy(1) + '" stroke="#CFE3EA"/>';
        rel.forEach(function (b) {
          if (b.ours != null) s += '<circle cx="' + sx(b.p) + '" cy="' + sy(b.ours) + '" r="6" fill="#127A55"><title>Dewpoint ' + Math.round(b.p * 100) + "% bin: happened " + pct(b.ours) + " of " + b.oursN + "</title></circle>";
          if (b.market != null) s += '<rect x="' + (sx(b.p) - 5) + '" y="' + (sy(b.market) - 5) + '" width="10" height="10" transform="rotate(45 ' + sx(b.p) + " " + sy(b.market) + ')" fill="#C8372D"><title>Market ' + Math.round(b.p * 100) + "% bin: happened " + pct(b.market) + " of " + b.marketN + "</title></rect>";
        });
        s += '<text x="' + (W / 2) + '" y="' + (H - 4) + '" font-size="12" text-anchor="middle" fill="#4A5A61">Forecast probability</text>';
        $("[data-sc-rel]").innerHTML = s;
      };
      $("[data-lead-seg]").addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b) return;
        lead = b.getAttribute("data-v");
        $$("[data-lead-seg] button").forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
        draw();
      });
      sel.addEventListener("change", drawLog);
      draw();
    }).catch(fail);
  }

  /* ---------- Archive ---------- */
  if (page === "archive") {
    var showDay = function (d, btn) {
      $$("[data-arch-list] button").forEach(function (x) { x.setAttribute("aria-current", x === btn); });
      $("[data-arch-cards]").innerHTML = '<p class="note">Loading…</p>';
      api("day", "&d=" + d).then(function (day) {
        $("[data-arch-title]").textContent = day.dateLabel;
        var settled = day.cities.filter(function (c) { return c.settled != null; }).length;
        $("[data-arch-sub]").textContent = "Published at " + day.quotedAt + " the day before · " + settled + " of " + day.cities.length + " settled" + (settled ? " · ✓ marks the bracket that paid" : "");
        $("[data-arch-cards]").innerHTML = day.cities.map(function (c) { return card(c, { charts: true }); }).join("");
        history.replaceState(null, "", "?d=" + d);
      }).catch(fail);
    };
    Promise.all([mePromise, api("archive")]).then(function (r) {
      var days = r[1].days || [];
      gate("content");
      if (!days.length) { $("[data-arch-cards]").innerHTML = '<p class="note">The first archived board appears after the first daily run.</p>'; return; }
      var list = $("[data-arch-list]");
      list.innerHTML = days.map(function (d) {
        return '<button type="button" data-d="' + esc(d.date) + '"><span>' + esc(d.dateLabel) + "</span><span>" + d.settled + "/" + d.cities + " settled</span></button>";
      }).join("");
      list.addEventListener("click", function (e) { var b = e.target.closest("button"); if (b) showDay(b.getAttribute("data-d"), b); });
      var want = new URLSearchParams(location.search).get("d");
      var btn = (want && $('[data-d="' + want + '"]', list)) || $("button", list);
      showDay(btn.getAttribute("data-d"), btn);
    }).catch(fail);
  }

  /* ---------- Rain desk ---------- */
  if (page === "rain") {
    var STATUS = {
      "EDGE (live)": ['<span class="badge" style="background:#E6F4EC;color:#0E6346">Edge</span>', 0],
      "watch: backtest lead": ['<span class="badge" style="background:#EEF5F7;color:#16303A">Watch</span>', 1],
      "fading": ['<span class="badge">Fading</span>', 2],
      "no edge live": ['<span class="note">No edge</span>', 3],
      "no edge in backtest": ['<span class="note">No edge yet</span>', 4]
    };
    var stat = function (s) { return (STATUS[s] || ['<span class="note">' + esc(s) + "</span>", 5]); };
    var cents = function (x) { return x == null ? "–" : Math.round(x * 100) + "¢"; };
    var sigCell = function (s) {
      if (s === "yes") return '<span class="badge" style="background:#E6F4EC;color:#0E6346">Lean Yes</span>';
      if (s === "no") return '<span class="badge" style="background:#FBE9E7;color:#9A2A22">Lean No</span>';
      return '<span class="note">No trade</span>';
    };
    var gapCell = function (c) {
      if (c.market == null) return "–";
      var g = Math.round((c.dewpoint - c.market) * 100);
      return '<span style="color:' + (g > 0 ? "#127A55" : g < 0 ? "#C8372D" : "inherit") + '">' + (g ? sg(g) : "0") + "</span>";
    };
    Promise.all([mePromise, api("rain")]).then(function (r) {
      var d = r[1], byKey = {};
      (d.cities || []).forEach(function (c) { byKey[c.key] = c; });
      gate("content");
      var s = d.summary || {}, bt = s.backtestDays || [];
      var watch = (d.cities || []).filter(function (c) { return /watch|EDGE/.test(c.status); }).length;
      var sigs = d.board ? d.board.cities.filter(function (c) { return c.signal; }).length : 0;
      $("[data-rain-kpis]").innerHTML = [
        { l: "Signals on tomorrow’s board", v: sigs, s: "Gap beats fees by " + Math.round((d.edgeMin || 0.06) * 100) + "¢+" },
        { l: "Cities on the watch list", v: watch, s: "7%+ sharper than the market in the backtest" },
        { l: "Live Brier, Dewpoint vs market", v: s.dewpoint == null ? "–" : num(s.dewpoint), s: s.market == null ? "First grades after the first settled day" : "Market " + num(s.market) + " · " + s.liveCityDays + " city-days" },
        { l: "Live paper P&L per signal", v: s.pnlCents == null ? "–" : sg(Math.round(s.pnlCents)) + "¢", s: s.trades + " signals graded" }
      ].map(function (k) { return '<div class="kpi"><span class="l">' + esc(k.l) + '</span><span class="v">' + esc(k.v) + '</span><span class="s">' + esc(k.s) + "</span></div>"; }).join("");
      var order = function (a, b) { return stat(a.status)[1] - stat(b.status)[1] || ((b.backtest && b.backtest.skill) || -9) - ((a.backtest && a.backtest.skill) || -9); };
      if (d.board) {
        $("[data-rain-board-title]").textContent = "Board for " + dayLabel(d.board.targetDate);
        var pub = d.board.cities[0] && d.board.cities[0].publishedAt;
        $("[data-rain-board-note]").textContent = (pub ? "Published " + new Date(pub).toLocaleString("en-US", { weekday: "short", hour: "numeric", minute: "2-digit", timeZoneName: "short" }) + ". " : "") +
          "Market = mid of bid and ask at the snapshot. Watch-list cities first.";
        $("[data-rain-board]").innerHTML = d.board.cities.map(function (c) { return Object.assign({ status: (byKey[c.key] || {}).status, backtest: (byKey[c.key] || {}).backtest }, c); })
          .sort(order).map(function (c) {
            return "<tr><td>" + esc(c.name) + "</td><td>" + stat(c.status)[0] + '</td><td class="r num">' + cents(c.market) + '</td><td class="r num"><strong>' + pct(c.dewpoint) +
              '</strong></td><td class="r num">' + gapCell(c) + "</td><td>" + sigCell(c.signal) + "</td></tr>";
          }).join("");
      } else {
        $("[data-rain-board]").innerHTML = '<tr><td colspan="6" class="note">The first rain board appears after the daily 11:00 a.m. ET run.</td></tr>';
      }
      if (d.results) {
        $("[data-rain-results-wrap]").hidden = false;
        $("[data-rain-results-title]").textContent = "Last settled board: " + dayLabel(d.results.targetDate);
        $("[data-rain-results]").innerHTML = d.results.cities.slice().sort(function (a, b) { return (b.signal ? 1 : 0) - (a.signal ? 1 : 0); }).map(function (c) {
          var res = c.rained == null ? '<span class="note">Pending</span>' : c.rained ? '<strong style="color:#127A55">Rained</strong>' : '<span class="note">Dry</span>';
          return "<tr><td>" + esc(c.name) + '</td><td class="r num">' + cents(c.market) + '</td><td class="r num">' + pct(c.dewpoint) + "</td><td>" + sigCell(c.signal) + "</td><td>" + res + "</td></tr>";
        }).join("");
      }
      $("[data-rain-edge-note]").textContent = "Skill = how much lower our Brier score was than the market’s in the backtest (" +
        (bt.length ? dayLabel(bt[0]) + " to " + dayLabel(bt[1]) : "Jul to Dec") + "). A city earns an edge call after " + (d.liveMinDays || 40) +
        "+ graded live days that beat the market and make money on paper. With 38 cities tested, some backtest leads will be luck.";
      $("[data-rain-edge]").innerHTML = (d.cities || []).slice().sort(order).map(function (c) {
        var b = c.backtest || {}, lv = c.live || {}, sk = b.skill == null ? null : b.skill * 100, w = sk == null ? 0 : Math.max(-30, Math.min(30, sk));
        var bar = '<div style="position:relative;height:10px;background:#EEF5F7;border-radius:5px"><div style="position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:#9FB6BE"></div>' +
          '<div style="position:absolute;' + (w >= 0 ? "left:50%" : "right:50%") + ";width:" + (Math.abs(w) / 30 * 50).toFixed(1) + "%;height:10px;border-radius:5px;background:" + (w >= 0 ? "#127A55" : "#C8372D") + '"></div></div>';
        return "<tr><td>" + esc(c.name) + "</td><td>" + stat(c.status)[0] + '</td><td class="r num">' + (b.days || "–") + "</td><td>" + bar + '</td><td class="r num">' +
          (sk == null ? "–" : Math.round(sk) ? sg(Math.round(sk)) + "%" : "0%") + '</td><td class="r num">' + (lv.days || 0) + '</td><td class="r num">' + num(lv.dewpoint) +
          '</td><td class="r num">' + num(lv.market) + '</td><td class="r num">' + (lv.trades || 0) + '</td><td class="r num">' + (lv.pnlCents == null ? "–" : sg(Math.round(lv.pnlCents)) + "¢") + "</td></tr>";
      }).join("");
    }).catch(fail);
  }

  /* ---------- Account (works for signed-in non-members too) ---------- */
  if (page === "account") {
    var drawMe = function (me) {
      $("[data-acct-email]").textContent = "Signed in as " + me.email;
      var date = function (t) { return t ? new Date(t * 1000).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" }) : ""; };
      var rows = [["Status", me.member ? "Active" + (me.status && me.status !== "active" ? " (" + me.status.replace("_", " ") + ")" : "") : "No active membership"],
        ["Plan", me.plan || "None"]];
      if (me.renews) rows.push(["Renews", date(me.renews)]);
      if (me.endsAt) rows.push(["Ends", date(me.endsAt)]);
      if (me.since) rows.push(["Account created", new Date(me.since).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })]);
      $("[data-acct-plan]").innerHTML = rows.map(function (r) { return "<dt>" + r[0] + "</dt><dd>" + esc(r[1]) + "</dd>"; }).join("");
      $("[data-portal]").hidden = !me.billing;
      $("[data-reserve]").hidden = !!me.member;
      $("[data-acct-note]").textContent = me.source === "comp" ? "Complimentary access, granted by the Dewpoint desk."
        : me.billing ? "Billing, invoices, card changes and cancellation are handled by Stripe. Cancelling keeps access to the end of the period you paid for."
        : "Core opens once the public track record is published. Reserve a founding seat to hear first.";
      gate("content");
    };
    mePromise.then(drawMe).catch(fail);
    $("[data-refresh]").addEventListener("click", function (e) {
      e.target.disabled = true;
      api("me", "&refresh=1").then(drawMe).catch(fail).finally(function () { e.target.disabled = false; });
    });
    $("[data-portal]").addEventListener("click", function (e) {
      e.target.disabled = true;
      api("portal", "", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
        .then(function (j) { location.href = j.url; })
        .catch(function (err) { var m = $("[data-portal-msg]"); m.hidden = false; m.className = "msg err"; m.textContent = err.message; e.target.disabled = false; });
    });
    if (window.DPAuth) DPAuth.wire($(".acct"));
    $$(".acct form").forEach(function (form) {
      var kind = form.getAttribute("data-form");
      var msg = $("[data-msg]", form);
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var data = kind === "password" ? { current: form.elements.current.value, password: form.elements.password.value }
          : { password: form.elements.delpw.value };
        if (kind === "delete" && !confirmDelete(form)) return;
        DPAuth.post(kind, data).then(function (r) {
          msg.hidden = false;
          msg.className = "msg " + (r.ok ? "ok" : "err");
          msg.textContent = r.ok ? (kind === "password" ? "Password changed. Other devices are signed out." : "Deleted.") : r.error;
          if (r.ok && kind === "password") form.reset();
          if (r.ok && kind === "delete") location.href = "/login?m=deleted";
        });
      });
    });
  }
  // Two-step delete without a browser dialog: the first press arms the button.
  function confirmDelete(form) {
    var b = $("button[type=submit]", form);
    if (b.getAttribute("data-armed") === "1") return true;
    b.setAttribute("data-armed", "1");
    b.textContent = "Press again to delete permanently";
    setTimeout(function () { b.removeAttribute("data-armed"); b.textContent = "Delete my account"; }, 6000);
    return false;
  }
})();
