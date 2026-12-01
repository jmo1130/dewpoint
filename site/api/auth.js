// Dewpoint member accounts: sign up, verify email, sign in, sign out, forgot/reset password.
//   POST /api/auth?a=signup  {email, password}
//   GET  /api/auth?a=verify&t=...         (link in the verification email)
//   POST /api/auth?a=resend  {email}      (re-send the verification email)
//   POST /api/auth?a=login   {email, password}
//   POST /api/auth?a=logout
//   POST /api/auth?a=forgot  {email}
//   POST /api/auth?a=reset   {token, password}
//   POST /api/auth?a=password {current, password}   (signed in)
//   POST /api/auth?a=delete   {password}            (signed in)
"use strict";
const L = require("./_lib/core");

const VERIFY_TTL = 24 * 3600;
const RESET_TTL = 30 * 60;
const SENT = "If that address can be used, we've emailed it. Check your inbox (and spam) for a link from Dewpoint.";

async function sendVerify(email) {
  const t = await L.makeToken("verify", email, VERIFY_TTL);
  await L.sendEmail(email, "Confirm your Dewpoint account",
    `Welcome to Dewpoint.\n\nConfirm your email to finish setting up your account:\n${L.SITE_URL}/api/auth?a=verify&t=${t}\n\n` +
    `The link works for 24 hours. If you didn't create a Dewpoint account, ignore this email.\n\nDewpoint · Forecasts that settle.`);
}
async function sendReset(email) {
  const t = await L.makeToken("reset", email, RESET_TTL);
  await L.sendEmail(email, "Reset your Dewpoint password",
    `Someone (hopefully you) asked to reset the password for this Dewpoint account.\n\n` +
    `Choose a new password here:\n${L.SITE_URL}/reset?t=${t}\n\nThe link works once, for 30 minutes. ` +
    `Resetting signs out every other device. If you didn't ask for this, ignore this email; your password hasn't changed.\n\nDewpoint`);
}

async function signedIn(req) {
  const me = await L.currentSession(req, null);
  if (!me) throw new L.HttpError(401, "Please sign in again.", { signin: true });
  return me;
}

const actions = {
  // POST /api/auth?a=password {current, password}: change password while signed in
  async password(req, res) {
    L.assertPost(req);
    const me = await signedIn(req);
    const b = await L.body(req);
    await L.rateLimit("login:" + me.email, 10, 900);
    if (typeof b.current !== "string" || !(await L.checkPassword(b.current, me.user.hash)))
      throw new L.HttpError(400, "Your current password isn't right.", { field: "current" });
    const bad = L.passwordProblem(b.password, me.email);
    if (bad) throw new L.HttpError(400, bad, { field: "password" });
    const user = me.user;
    user.hash = await L.hashPassword(b.password);
    user.pv = (user.pv || 0) + 1; // other devices are signed out; this one gets a fresh cookie
    user.passwordChanged = new Date().toISOString();
    await L.putUser(user);
    await L.sendEmail(me.email, "Your Dewpoint password was changed",
      `The password for your Dewpoint account was just changed and other devices were signed out.\n\n` +
      `If this wasn't you, reset it now at ${L.SITE_URL}/forgot and write to desk@dewpoint.markets.\n\nDewpoint`).catch(console.error);
    const sess = L.newSession(user, me.member);
    L.send(res, 200, { ok: true }, { "Set-Cookie": L.sessionCookie(sess) });
  },

  // POST /api/auth?a=delete {password}: delete the login. Billing is cancelled separately in Stripe.
  async delete(req, res) {
    L.assertPost(req);
    const me = await signedIn(req);
    const b = await L.body(req);
    await L.rateLimit("login:" + me.email, 10, 900);
    if (typeof b.password !== "string" || !(await L.checkPassword(b.password, me.user.hash)))
      throw new L.HttpError(400, "That password isn't right.", { field: "password" });
    if (me.member && me.member.ok && me.member.source === "stripe" && !me.member.endsAt)
      throw new L.HttpError(409, "Cancel your Core subscription under Manage billing first, then delete the account.");
    await L.deleteUser(me.email);
    L.send(res, 200, { ok: true }, { "Set-Cookie": L.sessionCookie(null) });
  },

  async signup(req, res) {
    L.assertPost(req);
    const b = await L.body(req);
    const email = L.normEmail(b.email);
    if (!email) throw new L.HttpError(400, "Enter a valid email address.");
    const bad = L.passwordProblem(b.password, email);
    if (bad) throw new L.HttpError(400, bad, { field: "password" });
    await L.rateLimit("signup-ip:" + L.clientIp(req), 20, 3600);
    await L.rateLimit("mail:" + email, 5, 3600);
    const user = { email, hash: await L.hashPassword(b.password), verified: false, pv: 0, created: new Date().toISOString() };
    if (await L.putUser(user, true)) {
      await sendVerify(email);
    } else {
      // Account exists: don't reveal it on screen; tell the owner by email instead.
      await L.sendEmail(email, "Your Dewpoint account",
        `Someone tried to create a Dewpoint account with this email, but you already have one.\n\n` +
        `Sign in: ${L.SITE_URL}/login\nForgot your password? ${L.SITE_URL}/forgot\n\nIf this wasn't you, no action is needed.\n\nDewpoint`);
    }
    L.send(res, 200, { ok: true, message: SENT });
  },

  async verify(req, res) {
    const email = await L.useToken("verify", L.query(req).get("t"));
    if (!email) return L.redirect(res, "/login?m=link-expired");
    const user = await L.getUser(email);
    if (!user) return L.redirect(res, "/login?m=link-expired");
    if (!user.verified) { user.verified = true; user.verifiedAt = new Date().toISOString(); await L.putUser(user); }
    L.redirect(res, "/login?m=verified&email=" + encodeURIComponent(email));
  },

  async resend(req, res) {
    L.assertPost(req);
    const email = L.normEmail((await L.body(req)).email);
    if (!email) throw new L.HttpError(400, "Enter a valid email address.");
    await L.rateLimit("mail:" + email, 5, 3600);
    const user = await L.getUser(email);
    if (user && !user.verified) await sendVerify(email);
    L.send(res, 200, { ok: true, message: SENT });
  },

  async login(req, res) {
    L.assertPost(req);
    const b = await L.body(req);
    const email = L.normEmail(b.email);
    if (!email || typeof b.password !== "string" || b.password.length > 200) throw new L.HttpError(400, "Enter your email and password.");
    await L.rateLimit("login-ip:" + L.clientIp(req), 30, 900);
    await L.rateLimit("login:" + email, 10, 900);
    const user = await L.getUser(email);
    const ok = await L.checkPassword(b.password, user ? user.hash : L.DUMMY_HASH);
    if (!user || !ok) throw new L.HttpError(401, "That email and password don't match an account.");
    if (!user.verified) throw new L.HttpError(403, "Confirm your email first. We can send the link again.", { unverified: true });
    let m;
    try { m = await L.membership(email); } catch (e) { console.error(e); m = { ok: false, error: true }; }
    user.lastLogin = new Date().toISOString();
    await L.putUser(user);
    L.send(res, 200, { ok: true, member: !!m.ok }, { "Set-Cookie": L.sessionCookie(L.newSession(user, m)) });
  },

  async logout(req, res) {
    L.assertPost(req);
    L.send(res, 200, { ok: true }, { "Set-Cookie": L.sessionCookie(null) });
  },

  async forgot(req, res) {
    L.assertPost(req);
    const email = L.normEmail((await L.body(req)).email);
    if (!email) throw new L.HttpError(400, "Enter a valid email address.");
    await L.rateLimit("forgot-ip:" + L.clientIp(req), 20, 3600);
    await L.rateLimit("mail:" + email, 5, 3600);
    const user = await L.getUser(email);
    if (user) await sendReset(email);
    L.send(res, 200, { ok: true, message: SENT });
  },

  async reset(req, res) {
    L.assertPost(req);
    const b = await L.body(req);
    await L.rateLimit("reset-ip:" + L.clientIp(req), 20, 3600);
    // Check the new password before using up the link, so a weak first try doesn't burn it.
    const peek = await L.peekToken("reset", b.token);
    if (!peek) throw new L.HttpError(400, "This reset link has expired or was already used. Ask for a new one.", { expired: true });
    const bad = L.passwordProblem(b.password, peek);
    if (bad) throw new L.HttpError(400, bad, { field: "password" });
    const email = await L.useToken("reset", b.token);
    const user = email && (await L.getUser(email));
    if (!user) throw new L.HttpError(400, "This reset link has expired. Ask for a new one.", { expired: true });
    user.hash = await L.hashPassword(b.password);
    user.pv = (user.pv || 0) + 1; // signs out every existing session
    user.verified = true;         // they proved they own the inbox
    user.passwordChanged = new Date().toISOString();
    await L.putUser(user);
    await L.sendEmail(email, "Your Dewpoint password was changed",
      `The password for your Dewpoint account was just changed and other devices were signed out.\n\n` +
      `If this wasn't you, reset it now at ${L.SITE_URL}/forgot and write to desk@dewpoint.markets.\n\nDewpoint`).catch(console.error);
    let m;
    try { m = await L.membership(email); } catch (e) { m = { ok: false, error: true }; }
    L.send(res, 200, { ok: true, member: !!m.ok }, { "Set-Cookie": L.sessionCookie(L.newSession(user, m)) });
  },
};

module.exports = L.wrap(async (req, res) => {
  L.requireConfig();
  const a = L.query(req).get("a");
  const fn = Object.prototype.hasOwnProperty.call(actions, a) && actions[a];
  if (!fn) throw new L.HttpError(404, "Unknown action.");
  await fn(req, res);
});
