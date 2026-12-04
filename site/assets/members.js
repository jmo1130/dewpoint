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
  function climateWindow(c) {
    // Kalshi daily highs use the NWS climate day: local standard time, midnight to midnight.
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
  function card(c, opts) {
    opts = opts || {};
    var maxAbs = Math.max.apply(null, c.brackets.map(function (b) { return Math.abs(b.edge); }).concat([10]));
    var rows = c.brackets.map(function (b) {
      var cls = [b.bracket === c.bestBracket && Math.abs(c.bestEdge) >= 5 ? "best" : "", b.won ? "won" : ""].join(" ").trim();
      var w = Math.round(Math.abs(b.edge) / maxAbs * 34);
      return '<tr class="' + cls + '"><td>' + esc(b.bracket) + (b.won ? " ✓" : "") + "</td><td>" + b.bid + "/" + b.ask +
        "</td><td>" + b.market + "¢</td><td>" + b.fair + '%</td><td class="' + (b.edge >= 5 ? "pos" : b.edge <= -5 ? "neg" : "") + '">' + sg(b.edge) +
        '<span class="bar" style="width:' + w + "px;background:" + (b.edge >= 0 ? "#127A55" : "#C8372D") + '"></span></td></tr>';
    }).join("");
    var top = c.brackets.reduce(function (a, b) { return b.fair > a.fair ? b : a; });
    var topM = c.brackets.reduce(function (a, b) { return b.market > a.market ? b : a; });
    var vol = c.brackets.reduce(function (s, b) { return s + (b.volume || 0); }, 0);
    var chips = [];
    if (Math.abs(c.bestEdge) >= 5) chips.push('<span class="chip ' + (c.bestEdge > 0 ? "g" : "r") + '">' + (c.bestEdge > 0 ? "Priced below our fair value" : "Priced above our fair value") + ": " + esc(c.bestBracket) + " · " + sg(c.bestEdge) + " pts</span>");
    else chips.push('<span class="chip">Model and market agree</span>');
    if (top.bracket !== topM.bracket) chips.push('<span class="chip">Favourite differs: ours ' + esc(top.bracket) + ", market " + esc(topM.bracket) + "</span>");
    if (c.settled != null) chips.push('<span class="chip mono">Settled ' + c.settled + "°</span>");
    var obs = c.obsMaxSoFar != null && opts.live ? "<dt>Observed high so far</dt><dd>" + Math.round(c.obsMaxSoFar) + "° at the snapshot</dd>" : "";
    var lo = Math.round(c.mu - 1.28 * c.sigma), hi = Math.round(c.mu + 1.28 * c.sigma);
    return '<article class="card' + (Math.abs(c.bestEdge) >= 5 ? " has-edge" : "") + '" data-key="' + esc(c.key) + '">' +
      '<div class="card-top"><div><div class="stn">' + esc(c.station) + '</div><h3>' + esc(c.city) + '</h3><div class="sub">' + esc(c.name) + '</div></div>' +
      '<div class="hi"><div class="v">' + esc(c.ourHigh) + '</div><div class="s">our high · ±' + num(c.sigma, 1) + "°</div></div></div>" +
      '<div class="chips">' + chips.join("") + "</div>" +
      '<table><thead><tr><th>Bracket</th><th>Bid/Ask</th><th>Mid</th><th>Fair</th><th>Gap</th></tr></thead><tbody>' + rows + "</tbody></table>" +
      "<details><summary>Show the work</summary><div class=\"why\"><dl>" +
      "<dt>Forecast high</dt><dd>" + num(c.mu, 1) + "° ± " + num(c.sigma, 1) + "°</dd>" +
      "<dt>80% range</dt><dd>" + lo + "° to " + hi + "°</dd>" +
      "<dt>Our favourite</dt><dd>" + esc(top.bracket) + " at " + top.fair + "% (market " + top.market + "¢)</dd>" +
      "<dt>Market favourite</dt><dd>" + esc(topM.bracket) + " at " + topM.market + "¢ (ours " + topM.fair + "%)</dd>" +
      obs +
      "<dt>Inputs blended</dt><dd>" + (c.nModels || "–") + " forecasts plus ensembles, station-calibrated</dd>" +
      "<dt>Settles on</dt><dd>" + esc(c.station) + " · NWS Daily Climate Report</dd>" +
      "<dt>Contracts traded</dt><dd>" + vol.toLocaleString() + "</dd>" +
      '</dl><a href="https://kalshi.com/markets/' + esc(c.series.toLowerCase()) + '" target="_blank" rel="noopener">Open ' + esc(c.series) + " on Kalshi ↗</a></div></details>" +
      '<div class="card-foot"><span>' + (opts.live ? countdown(c) : "Climate day " + dayLabel(c.targetDate)) + '</span><span class="mono">' + esc(c.series) + "</span></div></article>";
  }

  /* ---------- who's signed in (header) ---------- */
  var mePromise = api("me").then(function (me) {
    var w = $("[data-who]"); if (w) w.textContent = me.email;
    return me;
  });

  /* ---------- Today's desk ---------- */
  if (page === "desk") {
    var state = { lead: null, filter: "all", sort: "edge", q: "" };
    var desk;
    var render = function () {
      var board = desk.boards.filter(function (b) { return b.lead === state.lead; })[0] || desk.boards[0];
      $("[data-desk-title]").textContent = "Board for " + board.forDateLabel;
      $("[data-desk-sub]").textContent = board.label + " forecast · quoted at " + desk.quotedAt + " on " + dayLabel(desk.runTs.slice(0, 10)) + " · " + board.cities.length + " cities";
      var gaps = board.cities.filter(function (c) { return Math.abs(c.bestEdge) >= 5; });
      var big = board.cities.slice().sort(function (a, b) { return Math.abs(b.bestEdge) - Math.abs(a.bestEdge); })[0];
      $("[data-desk-strip]").innerHTML =
        '<div><div class="l">Snapshot</div><div class="v">' + esc(desk.quotedAt) + "</div></div>" +
        '<div><div class="l">Cities priced</div><div class="v">' + board.cities.length + "</div></div>" +
        '<div><div class="l">Gaps of 5+ pts</div><div class="v">' + gaps.length + "</div></div>" +
        '<div><div class="l">Largest gap</div><div class="v">' + (big ? esc(big.station) + " " + sg(big.bestEdge) : "–") + "</div></div>";
      var q = state.q.toLowerCase();
      var list = board.cities.filter(function (c) {
        if (state.filter === "edge" && Math.abs(c.bestEdge) < 5) return false;
        if (state.filter === "agree" && Math.abs(c.bestEdge) >= 5) return false;
        return !q || (c.city + " " + c.station + " " + c.name + " " + c.series).toLowerCase().indexOf(q) >= 0;
      });
      var vol = function (c) { return c.brackets.reduce(function (s, b) { return s + (b.volume || 0); }, 0); };
      list.sort(state.sort === "city" ? function (a, b) { return a.city.localeCompare(b.city); }
        : state.sort === "vol" ? function (a, b) { return vol(b) - vol(a); }
        : function (a, b) { return Math.abs(b.bestEdge) - Math.abs(a.bestEdge); });
      $("[data-cards]").innerHTML = list.length ? list.map(function (c) { return card(c, { live: true }); }).join("")
        : '<p class="note">No cities match.</p>';
    };
    Promise.all([mePromise, api("desk")]).then(function (r) {
      desk = r[1];
      desk.boards = (desk.boards || []).filter(function (b) { return (b.kind || "high") === "high"; });
      if (!desk.boards || !desk.boards.length) throw Object.assign(new Error(""), { status: 404 });
      state.lead = desk.boards[0].lead;
      var seg = $("[data-day-seg]");
      seg.innerHTML = desk.boards.map(function (b) {
        return '<button type="button" data-v="' + b.lead + '" aria-pressed="' + (b.lead === state.lead) + '">' + esc(b.label) + " · " + esc(b.forDateLabel) + "</button>";
      }).join("");
      seg.addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b) return;
        state.lead = +b.getAttribute("data-v");
        $$("button", seg).forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
        render();
      });
      $("[data-filter]").addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b) return;
        state.filter = b.getAttribute("data-v");
        $$("[data-filter] button").forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
        render();
      });
      $("[data-sort]").addEventListener("change", function (e) { state.sort = e.target.value; render(); });
      $("[data-q]").addEventListener("input", function (e) { state.q = e.target.value; render(); });
      gate("content");
      render();
      setInterval(render, 60000); // keeps the climate-day countdowns current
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
          return "<tr><td>" + esc(c.city) + ' <span class="note mono">' + esc(c.station) + '</span></td><td class="r num">' + x.days + '</td><td class="r num">' + num(x.brier) +
            '</td><td class="r num">' + num(x.marketBrier) + '</td><td class="r num ' + (x.skill > 0 ? "pos" : x.skill < 0 ? "neg" : "") + '">' + (x.skill == null ? "–" : (x.skill * 100).toFixed(1) + "%") +
            '</td><td class="r num">' + pct(x.topHit) + '</td><td class="r num">' + (x.paperPnl > 0 ? "+" : "") + x.paperPnl + "¢</td></tr>";
        }).join("");
        drawRel(sc.reliability[lead] || []);
        drawLog();
      };
      var drawLog = function () {
        var city = sel.value;
        var rows = sc.log.filter(function (r) { return String(r.lead) === lead && (!city || r.key === city); }).slice(0, 400);
        $("[data-sc-log]").innerHTML = rows.map(function (r) {
          return "<tr><td>" + dayLabel(r.date) + "</td><td>" + esc(r.city) + '</td><td class="r num">' + num(r.mu, 1) + "° ±" + num(r.sigma, 1) +
            '</td><td class="r num">' + r.high + '°</td><td class="num">' + esc(r.bracket) + '</td><td class="r num ' + (r.pModel > r.pMarket ? "pos" : "") + '">' + pct(r.pModel) +
            '</td><td class="r num">' + pct(r.pMarket) + '</td><td class="r num">' + num(r.brier) + '</td><td class="r num">' + num(r.marketBrier) +
            '</td><td class="r num ' + (r.paperPnl > 0 ? "pos" : r.paperPnl < 0 ? "neg" : "") + '">' + (r.paperPnl > 0 ? "+" : "") + Math.round(r.paperPnl) + "¢</td></tr>";
        }).join("") || '<tr><td colspan="10" class="note">Nothing graded for this filter yet.</td></tr>';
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
        $("[data-arch-cards]").innerHTML = day.cities.map(function (c) { return card(c); }).join("");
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
