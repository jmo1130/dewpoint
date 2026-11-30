/*
  Dewpoint site settings. This is the only file you need to edit to go live.
  Every value left as "" keeps a safe placeholder on the page.
*/
window.DEWPOINT = {
  // Contact address shown in the footer and on the legal pages.
  // Primary domain: dewpoint.markets. A .com fallback and social handle are still to be chosen.
  contactEmail: "desk@dewpoint.markets",

  // Newsletter signup. provider is "beehiiv" or "substack".
  // publicationUrl is your publication's home, for example
  //   "https://dewpoint.beehiiv.com"  or  "https://dewpoint.substack.com".
  // The signup form sends readers to that publication's subscribe page with
  // their email filled in. Leave it "" and the form says signup opens soon.
  newsletter: {
    provider: "beehiiv",
    publicationUrl: "https://dewpoint.beehiiv.com",
    // Beehiiv embedded subscribe form (Audience > Subscribe forms). When set,
    // the signup box at #join is Beehiiv's own form and the hero button
    // scrolls to it.
    beehiivFormId: "283792aa-f025-4ca0-8b7e-d664dac13d3b"
  },

  // Live engine data. false keeps the forecast track record private: the home
  // page shows a labelled sample board and the scorecard shows "starts" until
  // you flip this to true (and delete .vercelignore so the feed is deployed).
  liveData: false,

  // Paid plans. Keep paidOpen false until the track record shows an edge.
  // While false, the Core buttons collect founding-list emails instead of
  // taking payment. Paste Stripe Payment Links here when you open Core.
  paidOpen: false,
  stripe: {
    coreMonthly: "",    // https://buy.stripe.com/... $29 per month
    coreYearly: "",     // https://buy.stripe.com/... $290 per year
    foundingMonthly: "",// https://buy.stripe.com/... $19 per month, first 100
    customerPortal: ""  // https://billing.stripe.com/p/login/...
  },
  // Core founding-seat waitlist (no payment). Signups join the same Beehiiv
  // list as the free newsletter.
  // beehiivFormId: a Beehiiv subscribe form just for the waitlist, with a
  //   "Billing preference" dropdown. When set, #reserve shows that form and the
  //   waitlist is the Beehiiv segment of people who signed up through it.
  // Without a form id, #reserve sends readers to the Beehiiv subscribe page
  //   tagged utm_campaign=<campaign>, utm_content=monthly | annual | undecided.
  waitlist: {
    beehiivFormId: "",
    campaign: "core-waitlist"
  },
  foundingSeats: 100,
  foundingTaken: 0,

  // Date the public track record begins (YYYY-MM-DD). Shown on the scorecard.
  trackRecordStart: "2026-12-01"
};
