(function () {
  "use strict";
  var C = window.DEWPOINT || {};
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var sg = function (d) { return (d > 0 ? "+" : d < 0 ? "−" : "") + Math.abs(d); };
  var fmtDate = function (iso) {
    if (!iso) return "";
    var d = new Date(iso + "T12:00:00");
    return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  };

  /* Contact email and year */
  $$("[data-contact]").forEach(function (el) {
    if (!C.contactEmail) return;
    el.textContent = C.contactEmail;
    if (el.tagName === "A") el.href = "mailto:" + C.contactEmail;
  });
  $$("[data-year]").forEach(function (el) { el.textContent = new Date().getFullYear(); });
  $$("[data-track-start]").forEach(function (el) { el.textContent = fmtDate(C.trackRecordStart); });

  /* Newsletter signup */
  function subscribeUrl(email, intent) {
    var n = C.newsletter || {};
    if (!n.publicationUrl) return "";
    var base = n.publicationUrl.replace(/\/+$/, "");
    var q = "email=" + encodeURIComponent(email);
    if (n.provider === "beehiiv") q += "&utm_source=dewpoint-site&utm_medium=web&utm_campaign=" + encodeURIComponent(intent || "free");
    return base + "/subscribe?" + q;
  }
  var formId = (C.newsletter || {}).beehiivFormId;
  if (formId) {
    $$("form[data-signup]").forEach(function (form) {
      var note = form.parentNode.querySelector("[data-form-note]");
      var holder = document.createElement("div");
      if (form.closest("#join")) {
        holder.className = "beehiiv-embed";
        var sc = document.createElement("script");
        sc.async = true;
        sc.src = "https://subscribe-forms.beehiiv.com/v3/loader.js";
        sc.setAttribute("data-beehiiv-form", formId);
        holder.appendChild(sc);
        if (note) note.textContent = "";
      } else {
        var btn = form.querySelector("button");
        var link = document.createElement("a");
        link.className = btn.className;
        link.href = "#join";
        link.textContent = btn.textContent;
        holder.className = "signup";
        holder.appendChild(link);
      }
      form.parentNode.replaceChild(holder, form);
    });
    var at = document.createElement("script");
    at.async = true;
    at.src = "https://subscribe-forms.beehiiv.com/attribution.js";
    document.body.appendChild(at);
  }
  $$("form[data-signup]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var input = $("input[type=email]", form);
      var note = form.parentNode.querySelector("[data-form-note]");
      var email = (input.value || "").trim();
      if (!input.checkValidity() || !email) {
        if (note) note.textContent = "Enter a valid email address.";
        input.focus();
        return;
      }
      var url = subscribeUrl(email, form.getAttribute("data-signup"));
      if (url) {
        window.location.href = url;
      } else if (note) {
        note.textContent = "Signup opens with the first issue. Email " + (C.contactEmail || "us") + " to get on the list today.";
      }
    });
  });

  /* Pricing */
  var yearly = false;
  function renderPricing() {
    var amt = $("[data-core-amt]");
    if (!amt) return;
    amt.textContent = yearly ? "$290" : "$29";
    $("[data-core-per]").textContent = yearly ? "per year" : "per month";
    $("[data-core-save]").textContent = yearly ? "2 months free" : "";
    $$(".toggle button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-period") === (yearly ? "yearly" : "monthly"))); });

    var s = C.stripe || {};
    var coreLink = yearly ? s.coreYearly : s.coreMonthly;
    wirePlanButton($("[data-plan=core]"), coreLink, "Start Core", "Reserve a founding seat");
    wirePlanButton($("[data-plan=founding]"), s.foundingMonthly, "Claim a founding seat", "Reserve the $19 rate");
  }
  function wirePlanButton(btn, link, openLabel, closedLabel) {
    if (!btn) return;
    if (C.paidOpen && link) {
      btn.href = link;
      btn.textContent = openLabel;
      btn.removeAttribute("data-intent");
    } else {
      btn.href = "#reserve";
      btn.textContent = closedLabel;
      btn.setAttribute("data-intent", btn.getAttribute("data-plan") === "founding" ? "founding" : "core-waitlist");
    }
  }
  $$(".toggle button").forEach(function (b) {
    b.addEventListener("click", function () { yearly = b.getAttribute("data-period") === "yearly"; renderPricing(); });
  });
  $$("[data-plan]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      if (!btn.getAttribute("data-intent")) return;
      // Carry the pricing toggle into the waitlist form's billing choice.
      var pick = $("#reserve input[name=billing][value=" + (yearly ? "annual" : "monthly") + "]");
      if (pick) pick.checked = true;
      setTimeout(function () { var i = $("#reserve-email"); if (i) i.focus(); }, 300);
    });
  });

  /* Core founding-seat waitlist. No payment: the reader is subscribed to the
     free newsletter on Beehiiv, tagged utm_campaign=core-waitlist and
     utm_content=<billing choice>, so the waitlist is a Beehiiv segment. */
  function waitlistUrl(email, billing) {
    var n = C.newsletter || {};
    if (!n.publicationUrl) return "";
    var w = C.waitlist || {};
    return n.publicationUrl.replace(/\/+$/, "") + "/subscribe?email=" + encodeURIComponent(email) +
      "&utm_source=dewpoint-site&utm_medium=web&utm_campaign=" + encodeURIComponent(w.campaign || "core-waitlist") +
      "&utm_content=" + encodeURIComponent(billing);
  }
  var waitlistFormId = (C.waitlist || {}).beehiivFormId;
  if (waitlistFormId) {
    $$("form[data-reserve]").forEach(function (form) {
      var holder = document.createElement("div");
      holder.className = "beehiiv-embed";
      var sc = document.createElement("script");
      sc.async = true;
      sc.src = "https://subscribe-forms.beehiiv.com/v3/loader.js";
      sc.setAttribute("data-beehiiv-form", waitlistFormId);
      holder.appendChild(sc);
      form.parentNode.replaceChild(holder, form);
    });
  }
  $$("form[data-reserve]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var input = $("input[type=email]", form);
      var note = form.parentNode.querySelector("[data-reserve-note]");
      var email = (input.value || "").trim();
      if (!input.checkValidity() || !email) {
        if (note) note.textContent = "Enter a valid email address.";
        input.focus();
        return;
      }
      var picked = $("input[name=billing]:checked", form);
      var url = waitlistUrl(email, picked ? picked.value : "undecided");
      if (url) {
        window.location.href = url;
      } else if (note) {
        note.textContent = "Email " + (C.contactEmail || "us") + " to reserve a seat today.";
      }
    });
  });

  var seats = $("[data-seats]");
  if (seats) {
    var total = C.foundingSeats || 100, taken = Math.min(C.foundingTaken || 0, total);
    $("[data-seats-left]").textContent = (total - taken) + " of " + total + " left";
    seats.style.width = Math.max(2, taken / total * 100) + "%";
  }
  renderPricing();

  /* Morning board and tape */
  var board = $("[data-board]");
  if (board) {
    fetch(C.liveData ? "board.json" : "board.sample.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (data) {
      var cities = data.cities || [];
      if (!cities.length) return;
      var cur = 0;
      var tabs = $(".board-tabs", board);
      tabs.innerHTML = cities.map(function (c, i) {
        return '<button type="button" role="tab" aria-selected="' + (i === 0) + '" data-i="' + i + '">' + esc(c.station) + "</button>";
      }).join("");
      $$("button", tabs).forEach(function (b) {
        b.addEventListener("click", function () { cur = +b.getAttribute("data-i"); draw(); });
      });
      function draw() {
        var c = cities[cur];
        $$("button", tabs).forEach(function (b, i) { b.setAttribute("aria-selected", String(i === cur)); });
        $("[data-board-title]", board).textContent = c.city + " high, " + data.forDate;
        $("[data-board-hi]", board).textContent = c.ourHigh;
        $("[data-board-quoted]", board).textContent = data.quotedAt;
        $("[data-board-note]", board).textContent = c.note;
        $("[data-board-rows]", board).innerHTML = c.brackets.map(function (r) {
          var d = r.fair - r.market, w = Math.min(50, Math.abs(d) / 10 * 50);
          var col = d >= 3 ? "var(--green)" : d <= -3 ? "var(--red)" : "var(--muted)";
          return '<div class="brow' + (Math.abs(d) >= 5 ? " hl" : "") + '" role="row">' +
            '<span class="b" role="cell">' + esc(r.bracket) + '</span>' +
            '<span class="r" role="cell">' + r.market + '¢</span>' +
            '<span class="r" role="cell" style="font-weight:700">' + r.fair + '%</span>' +
            '<span class="edge" aria-hidden="true"><span class="axis"></span><span class="bar" style="left:' + (d >= 0 ? 50 : 50 - w) + '%;width:' + w + '%;background:' + col + '"></span></span>' +
            '<span class="r" role="cell" style="font-weight:700;color:' + col + '">' + sg(d) + '</span></div>';
        }).join("");
      }
      draw();
      $("[data-board-sample]", board).hidden = !data.sample;

      var tape = $("[data-tape]");
      if (tape) {
        var items = [];
        cities.forEach(function (c) {
          c.brackets.forEach(function (r) {
            var d = r.fair - r.market;
            if (Math.abs(d) >= 3) items.push({ stn: c.station, b: r.bracket, m: r.market, f: r.fair, d: d });
          });
        });
        var html = items.map(function (t) {
          var col = t.d >= 3 ? "var(--green-dk)" : "var(--red-dk)";
          return '<span class="tape-item"><span class="stn">' + esc(t.stn) + '</span><span class="dim">' + esc(t.b) + '</span><span>' + t.m + '¢</span><span class="dim">fair ' + t.f + '</span><span style="color:' + col + ';font-weight:700">' + sg(t.d) + "</span></span>";
        }).join("");
        var tag = data.sample ? '<span class="tape-tag">Sample board</span>' : "";
        $(".tape-track", tape).innerHTML = tag + html + tag + html;
        tape.hidden = !items.length;
      }
    }).catch(function () { board.hidden = true; });
  }

  /* Hero stats from the scorecard */
  var strip = $("[data-hero-stats]");
  if (strip) {
    loadScorecard().then(function (s) {
      if (!s || !s.summary || !s.summary.gradedDays) return;
      var m = s.summary;
      strip.innerHTML =
        '<div><div class="l">Our Brier, ' + m.windowDays + 'd</div><div class="v">' + m.brier.toFixed(3) + "</div></div>" +
        '<div><div class="l">Market Brier</div><div class="v">' + m.marketBrier.toFixed(3) + "</div></div>" +
        '<div><div class="l">Skill vs market</div><div class="v" style="color:' + (m.skill >= 0 ? "var(--green-dk)" : "var(--red-dk)") + '">' + (m.skill >= 0 ? "+" : "") + (m.skill * 100).toFixed(1) + "%</div></div>";
    }).catch(function () {});
  }

  function loadScorecard() {
    var sample = /[?&]sample=1/.test(location.search);
    if (!sample && !C.liveData) return Promise.resolve({ summary: { gradedDays: 0 } });
    return fetch(sample ? "scorecard.sample.json" : "scorecard.json", { cache: "no-cache" }).then(function (r) { return r.json(); });
  }

  /* Scorecard page */
  var sc = $("[data-scorecard]");
  if (sc) {
    loadScorecard().then(function (s) {
      var m = s.summary || {};
      if (!m.gradedDays) { $("[data-sc-empty]").hidden = false; return; }
      $("[data-sc-live]").hidden = false;
      $("[data-sc-sample]").hidden = !s.sample;
      $("[data-sc-range]").textContent = fmtDate(s.from) + " – " + fmtDate(s.to) + "  ·  " + s.cities.length + " cities  ·  updated " + fmtDate(s.updated);
      var skill = (m.skill * 100).toFixed(1);
      $("[data-sc-title]").textContent = m.skill > 0
        ? "Sharper than the market by " + skill + "% over " + m.windowDays + " days"
        : "Behind the market by " + Math.abs(skill) + "% over " + m.windowDays + " days";
      $("[data-sc-kpis]").innerHTML = [
        { l: "Dewpoint Brier, " + m.windowDays + " days", v: m.brier.toFixed(3), s: "Lower is better", c: "var(--green)" },
        { l: "Market-implied Brier", v: m.marketBrier.toFixed(3), s: "Same brackets, 11:00 a.m. ET prices", c: "var(--ink)" },
        { l: "Skill vs market", v: (m.skill >= 0 ? "+" : "") + skill + "%", s: "1 − ours ÷ market", c: m.skill >= 0 ? "var(--green)" : "var(--red)" },
        { l: "Brackets graded", v: m.bracketsGraded.toLocaleString("en-US"), s: m.gradedDays + " days × " + s.cities.length + " cities", c: "var(--ink)" }
      ].map(function (k) {
        return '<div class="kpi"><span class="l">' + esc(k.l) + '</span><span class="v" style="color:' + k.c + '">' + esc(k.v) + '</span><span class="s">' + esc(k.s) + "</span></div>";
      }).join("");

      var maxSkill = Math.max.apply(null, s.cities.map(function (c) { return Math.abs(1 - c.brier / c.marketBrier); }).concat([0.01]));
      $("[data-sc-cities]").innerHTML = s.cities.map(function (c) {
        var k = 1 - c.brier / c.marketBrier;
        return "<tr><td><strong>" + esc(c.city) + '</strong> <span class="mono note">' + esc(c.station) + "</span></td>" +
          '<td class="r num">' + c.brier.toFixed(3) + '</td><td class="r num" style="color:var(--muted)">' + c.marketBrier.toFixed(3) + "</td>" +
          '<td><div class="skillbar"><span class="track"><span class="fill" style="width:' + Math.max(2, Math.abs(k) / maxSkill * 100) + "%;background:" + (k >= 0 ? "var(--green)" : "var(--red)") + '"></span></span><span class="num r">' + (k >= 0 ? "+" : "−") + Math.abs(k * 100).toFixed(1) + "%</span></div></td></tr>";
      }).join("");

      $("[data-sc-settles-date]").textContent = fmtDate(s.latestSettles.date);
      $("[data-sc-settles]").innerHTML = s.latestSettles.rows.map(function (r) {
        return '<tr class="num"><td style="font-family:var(--sans);font-weight:600">' + esc(r.city) + '</td><td class="r">' + esc(r.cliHigh) + "°F</td><td>" + esc(r.bracket) +
          '</td><td class="r" style="font-weight:600;color:' + (r.ours > r.market ? "var(--green)" : "var(--red)") + '">' + r.ours + '%</td><td class="r" style="color:var(--muted)">' + r.market + "%</td></tr>";
      }).join("");

      drawRolling($("[data-sc-rolling]"), s.rolling);
      drawReliability($("[data-sc-reliability]"), s.reliability);
      if (s.csv) { var a = $("[data-sc-csv]"); a.href = s.csv; a.hidden = false; }
    }).catch(function () { $("[data-sc-empty]").hidden = false; });
  }

  function drawRolling(svg, rows) {
    if (!svg || !rows || rows.length < 2) return;
    var W = 660, H = 280, L = 48, R = 620, T = 30, B = 220;
    var vals = rows.reduce(function (a, r) { return a.concat([r.brier, r.marketBrier]); }, []);
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals), pad = (hi - lo) * 0.25 || 0.02;
    lo -= pad; hi += pad;
    var x = function (i) { return L + (R - L) * i / (rows.length - 1); };
    var y = function (v) { return B - (B - T) * (v - lo) / (hi - lo); };
    var pts = function (k) { return rows.map(function (r, i) { return x(i).toFixed(1) + "," + y(r[k]).toFixed(1); }).join(" "); };
    var band = rows.map(function (r, i) { return x(i).toFixed(1) + "," + y(r.brier).toFixed(1); }).concat(rows.slice().reverse().map(function (r, j) { return x(rows.length - 1 - j).toFixed(1) + "," + y(r.marketBrier).toFixed(1); }));
    var ticks = [0, 1, 2, 3].map(function (t) { var v = lo + (hi - lo) * (t + 0.5) / 4; return '<path d="M' + L + " " + y(v).toFixed(1) + " H" + R + '" stroke="#E3EEF1"/><text x="' + (L - 6) + '" y="' + (y(v) + 4).toFixed(1) + '" text-anchor="end">' + v.toFixed(3).replace(/^0/, "") + "</text>"; }).join("");
    var last = rows[rows.length - 1];
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.innerHTML =
      '<g font-family="JetBrains Mono, monospace" font-size="13" fill="#4A5A61">' + ticks +
      '<text x="' + L + '" y="242">' + esc(rows[0].date.slice(5)) + '</text><text x="' + R + '" y="242" text-anchor="end">' + esc(last.date.slice(5)) + "</text></g>" +
      '<path d="M' + L + " " + B + " H" + R + '" stroke="#0F1E24" stroke-width="1.2"/>' +
      '<polygon points="' + band.join(" ") + '" fill="#E3F3EB"/>' +
      '<polyline points="' + pts("marketBrier") + '" stroke="#C8372D" stroke-width="2.5" fill="none"/>' +
      '<polyline points="' + pts("brier") + '" stroke="#127A55" stroke-width="3" fill="none"/>' +
      '<circle cx="' + R + '" cy="' + y(last.brier).toFixed(1) + '" r="5" fill="#127A55"/><circle cx="' + R + '" cy="' + y(last.marketBrier).toFixed(1) + '" r="5" fill="#C8372D"/>' +
      '<text x="300" y="268" text-anchor="middle" font-size="13" fill="#4A5A61" font-family="Inter, sans-serif">Shaded band: the gap between us and the market</text>';
  }

  function drawReliability(svg, bins) {
    bins = (bins || []).filter(function (b) { return b.ours != null && b.market != null; });
    if (!svg || !bins.length) return;
    var L = 50, R = 500, T = 20, B = 360, max = 0.85;
    var x = function (p) { return L + (R - L) * p / max; };
    var y = function (p) { return B - (B - T) * p / max; };
    var grid = [0.2, 0.4, 0.6, 0.8].map(function (p) {
      return '<path d="M' + x(p) + " " + T + " V" + B + '" stroke="#E3EEF1"/><path d="M' + L + " " + y(p) + " H" + R + '" stroke="#E3EEF1"/>' +
        '<text x="' + x(p) + '" y="382" text-anchor="middle">' + p * 100 + '%</text><text x="42" y="' + (y(p) + 4) + '" text-anchor="end">' + p * 100 + "%</text>";
    }).join("");
    var line = function (k) { return bins.map(function (b) { return x(b.p).toFixed(1) + "," + y(b[k]).toFixed(1); }).join(" "); };
    svg.innerHTML =
      '<g font-family="JetBrains Mono, monospace" font-size="13" fill="#4A5A61">' + grid + "</g>" +
      '<path d="M' + L + " " + B + " H" + R + " M" + L + " " + B + " V" + T + '" stroke="#0F1E24" stroke-width="1.2" fill="none"/>' +
      '<path d="M' + L + " " + B + " L" + x(max) + " " + y(max) + '" stroke="#9CC6D4" stroke-width="2" stroke-dasharray="5 5"/>' +
      '<polyline points="' + line("market") + '" stroke="#C8372D" stroke-width="1.5" fill="none" opacity="0.6"/>' +
      bins.map(function (b) { var cx = x(b.p), cy = y(b.market); return '<path d="M' + cx + " " + (cy - 6) + " l6 6 l-6 6 l-6 -6z" + '" fill="#C8372D"/>'; }).join("") +
      '<polyline points="' + line("ours") + '" stroke="#127A55" stroke-width="2.5" fill="none"/>' +
      bins.map(function (b) { return '<circle cx="' + x(b.p).toFixed(1) + '" cy="' + y(b.ours).toFixed(1) + '" r="6" fill="#127A55" stroke="#fff" stroke-width="2"/>'; }).join("") +
      '<text x="275" y="398" text-anchor="middle" font-size="13" fill="#4A5A61" font-family="Inter, sans-serif">Forecast probability</text>' +
      '<text x="66" y="40" font-size="13" fill="#4A5A61" font-family="Inter, sans-serif">Observed frequency</text>';
  }
})();
