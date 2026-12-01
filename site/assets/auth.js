/* Dewpoint sign-in, sign-up, forgot and reset pages. Talks to /api/auth. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var params = new URLSearchParams(location.search);

  window.DPAuth = {
    post: function (action, data) {
      return fetch("/api/auth?a=" + action, {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(data || {})
      }).then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) { j.status = r.status; return j; });
      }, function () { return { status: 0, error: "Couldn't reach Dewpoint. Check your connection and try again." }; });
    },
    // Rough strength score (0-4) for the meter. The server enforces the real rules.
    strength: function (pw) {
      if (!pw) return 0;
      var s = 0;
      if (pw.length >= 12) s++;
      if (pw.length >= 16) s++;
      if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) s++;
      if (/\d/.test(pw) || /[^A-Za-z0-9]/.test(pw)) s++;
      if (/^(.)\1+$/.test(pw) || /^(password|dewpoint|12345)/i.test(pw)) s = 0;
      return pw.length < 12 ? Math.min(s, 1) : s;
    },
    wire: function (root) {
      $$("[data-show]", root).forEach(function (b) {
        b.addEventListener("click", function () {
          var i = document.getElementById(b.getAttribute("data-show"));
          var show = i.type === "password";
          i.type = show ? "text" : "password";
          b.textContent = show ? "Hide" : "Show";
          b.setAttribute("aria-label", show ? "Hide password" : "Show password");
        });
      });
      $$("[data-meter]", root).forEach(function (m) {
        var input = m.closest(".field").querySelector("input");
        input.addEventListener("input", function () {
          var s = DPAuth.strength(input.value);
          m.style.width = (s * 25) + "%";
          m.style.background = s >= 3 ? "#127A55" : s === 2 ? "#C98A1B" : "#C8372D";
        });
      });
    }
  };

  var card = $("[data-auth]");
  if (!card) return;
  DPAuth.wire(card);
  var kind = card.getAttribute("data-auth");
  var form = $("form", card);
  var msg = $("[data-msg]", card);
  var btn = $("button[type=submit]", form);

  function say(text, type) {
    msg.hidden = !text;
    msg.className = "msg " + (type || "info");
    msg.textContent = text || "";
  }
  function busy(on) { btn.disabled = on; btn.setAttribute("aria-busy", on ? "true" : "false"); }
  function val(name) { var i = form.elements[name]; return i ? i.value : ""; }
  function safeNext() {
    var n = params.get("next") || "";
    return /^\/members(\/[a-z]*)?$/.test(n) ? n : "/members";
  }
  function offline(r) {
    if (r.status === 503) { say("Member accounts aren't open yet. They open with Core.", "info"); return true; }
    return false;
  }

  if (params.get("email") && form.elements.email) form.elements.email.value = params.get("email");
  var m = params.get("m");
  if (m === "verified") say("Email confirmed. Sign in to continue.", "ok");
  if (m === "link-expired") say("That link has expired or was already used. Sign in, or ask for a new link below.", "err");
  if (m === "signed-out") say("You're signed out.", "info");
  if (m === "deleted") say("Your account has been deleted.", "info");
  if (kind === "reset" && !params.get("t")) say("This page needs the link from your reset email. Ask for a new one if it's missing.", "err");

  var resend = $("[data-resend]", card);
  if (resend) resend.addEventListener("click", function () {
    resend.disabled = true;
    DPAuth.post("resend", { email: val("email") }).then(function (r) {
      say(r.message || r.error, r.ok ? "ok" : "err");
      resend.disabled = false;
    });
  });

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    say("");
    var email = (val("email") || "").trim();
    if (form.elements.email && !form.elements.email.checkValidity()) { say("Enter a valid email address.", "err"); form.elements.email.focus(); return; }
    if ((kind === "signup" || kind === "reset")) {
      if (val("password").length < 12) { say("Use at least 12 characters.", "err"); form.elements.password.focus(); return; }
      if (val("password") !== val("confirm")) { say("The two passwords don't match.", "err"); form.elements.confirm.focus(); return; }
    }
    if (kind === "signup" && !form.elements.agree.checked) { say("Please agree to the terms to continue.", "err"); return; }
    busy(true);
    var req;
    if (kind === "login") req = DPAuth.post("login", { email: email, password: val("password") });
    else if (kind === "signup") req = DPAuth.post("signup", { email: email, password: val("password") });
    else if (kind === "forgot") req = DPAuth.post("forgot", { email: email });
    else req = DPAuth.post("reset", { token: params.get("t"), password: val("password") });
    req.then(function (r) {
      busy(false);
      if (offline(r)) return;
      if (kind === "login") {
        if (r.ok) { location.href = safeNext(); return; }
        if (resend) resend.hidden = !r.unverified;
        say(r.error, "err");
        return;
      }
      if (kind === "reset") {
        if (r.ok) { location.href = "/members"; return; }
        say(r.error, "err");
        return;
      }
      if (r.ok) {
        form.hidden = true;
        say(kind === "signup"
          ? "Check your inbox. We've sent a link to " + email + " to confirm your account. It works for 24 hours."
          : r.message, "ok");
      } else say(r.error, "err");
    });
  });
})();
