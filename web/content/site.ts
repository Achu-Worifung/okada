/**
 * Every word on the marketing site lives here.
 *
 * Edit this file to change copy; no JSX needs touching. Section components
 * read from these exports and lay out whatever they're given, so adding or
 * removing a feature / step / question just works.
 *
 * **This is a B2B site now.** It used to sell okada deliveries to whoever
 * needed a parcel moved across Accra. It now sells software to the companies
 * that move them — which is not a change of tone, it is a change of what kind
 * of company we are. §6 of the pivot plan puts it plainly: our own marketing
 * copy is evidence. A page that says *we* deliver is a page arguing we are the
 * courier, which is the exposure the whole pivot exists to remove (risk A9).
 * So nothing here says we deliver anything. The fleet delivers; we are what
 * they run on.
 */

import type { IconName } from "@/components/icons";

export const site = {
  name: "Fleet OS",
  /**
   * Used for canonical URLs, sitemap and Open Graph.
   *
   * Still the old domain, deliberately: it is the one we actually own and
   * serve from, and a canonical pointing at a domain that does not resolve is
   * worse than an unfashionable one. Change it here on the day the new domain
   * is live and every reference follows.
   */
  url: "https://okadadrop.com",
  tagline: "Dispatch software for Ghanaian delivery fleets.",
  description:
    "Fleet OS is the dispatch, tracking and proof-of-delivery software Ghanaian delivery fleets run on. Your riders, your brand, your licence — priced in cedis.",
  contactEmail: "hello@okadadrop.com",
  supportEmail: "support@okadadrop.com",
  phone: "+233 30 000 0000",
  address: "Osu, Accra, Ghana",
  /** Fleets run roughly 6am–10pm local, and we are not in that timezone (E2). */
  supportHours: "8am–8pm GMT, Monday to Saturday",
} as const;

/**
 * Primary nav. Hrefs are root-relative (`/#features`, not `#features`) so the
 * same bar works from the docs and legal pages, where a bare fragment would
 * point at an anchor that isn't on the page.
 */
export const nav = [
  { label: "What it does", href: "/#features" },
  { label: "How it works", href: "/#how-it-works" },
  { label: "Pricing", href: "/pricing" },
  { label: "FAQ", href: "/#faq" },
  { label: "Developers", href: "/developers" },
] as const;

export const hero = {
  status: "Built in Accra",
  headline: ["Dispatch, track and prove", "every delivery."],
  lead: "Fleet OS is the software your delivery company runs on. Your riders, your brand, your licence — we never touch a parcel and never take a cedi of your customers' money.",
  proof: [
    "Your brand on every tracking link",
    "Priced in cedis, VAT inclusive",
    "Works on one bar of signal",
  ],
  /** The live status rail — the real delivery states a dispatcher watches. */
  rail: [
    { label: "Finding a rider", detail: "8s" },
    { label: "Rider on the way", detail: "4 min" },
    { label: "In transit", detail: "21 min" },
    { label: "Delivered", detail: "Osu → Madina" },
  ],
} as const;

export type Feature = {
  id: string;
  icon: IconName;
  title: string;
  body: string;
};

// Not `as const`: the `satisfies Feature[]` checks below need mutable literals.
export const features = {
  heading: "Built for how Ghanaian fleets actually work",
  lead: "Onfleet, Shipday and the rest sell dispatch software everywhere. None of them were built for a market where addresses are digital codes, customers pay cash, and an SMS costs a fraction of a pesewa.",
  /** The two lead features get their own larger tiles; the rest sit in a row beneath. */
  lead_features: [
    {
      id: "board",
      icon: "grid",
      title: "A live board your dispatcher can work",
      body: "Every rider as a moving dot, every job in the queue, and what is going wrong at the top. Assign a job by hand, take it off a rider whose bike broke down, or send it back to the pool — without cancelling anything or losing the customer's tracking link.",
    },
    {
      id: "branding",
      icon: "shield",
      title: "Your name on it, not ours",
      body: "The tracking link your customer opens carries your name, your colours and your support number. So does the text message that sends it. They never learn we exist, because there is no reason they should.",
    },
  ] satisfies Feature[],
  supporting: [
    {
      id: "addresses",
      icon: "pin",
      title: "Addresses Ghanaians actually use",
      body: "GhanaPostGPS digital codes, your own saved places first, and a free geocoder underneath. No paid lookup for the pharmacy you deliver to every week.",
    },
    {
      id: "cash",
      icon: "wallet",
      title: "Cash, reconciled",
      body: "Most deliveries here are paid in cash to the rider. Every one is recorded against the job, so the end of the day is a report rather than an argument.",
    },
    {
      id: "sms",
      icon: "mail",
      title: "Local SMS, local prices",
      body: "Texts go through a Ghanaian aggregator at Ghanaian rates — a fraction of what an international gateway charges to reach the same phone.",
    },
    {
      id: "proof",
      icon: "check",
      title: "Proof at the door",
      body: "A photo, a signature, or a code the recipient reads out. Attached to the job, kept, and there when a customer says it never arrived.",
    },
    {
      id: "signal",
      icon: "signal",
      title: "Works on a weak signal",
      body: "Lean screens and small updates. Your riders are on mobile data that is metered and often scarce, and the app is built for that rather than around it.",
    },
    {
      id: "api",
      icon: "code",
      title: "Or no console at all",
      body: "Your customers' orders can arrive straight from their storefront through the API, or from a spreadsheet you already keep. Meeting the WhatsApp list where it is beats asking anyone to change how they work.",
    },
  ] satisfies Feature[],
};

export const howItWorks = {
  heading: "Four things, and you are running",
  lead: "From signing up to a rider on the road.",
  steps: [
    {
      title: "Your riders sign in",
      body: "They download the app, enter your fleet code, and appear on your board. No approval queue on our side — they are your riders.",
    },
    {
      title: "Jobs arrive however they already do",
      body: "Typed in from a phone call, imported from a spreadsheet, or posted by your customer's website through the API.",
    },
    {
      title: "Dispatch, or let it dispatch itself",
      body: "The loop offers each job to the nearest available rider and widens until someone takes it. Your dispatcher can override it at any point.",
    },
    {
      title: "Prove it landed",
      body: "The recipient follows a link in your name, and the handover is captured at the door. You have the record; we have none of the liability.",
    },
  ],
} as const;

export const benefits = {
  heading: "What you are replacing",
  lead: "Most Ghanaian fleets dispatch from a WhatsApp list and a phone. It works until it does not — and the day it does not is the day a customer asks where their package is and nobody can say.",
  points: [
    {
      title: "You know where every rider is",
      body: "Not who answered their phone last.",
    },
    {
      title: "You know what is going wrong",
      body: "Late, stuck, unassigned and failed, at the top of the screen, before your customer calls about it.",
    },
    {
      title: "Your customer stops calling you",
      body: "They have a link with your name on it that answers the question themselves.",
    },
    {
      title: "You can prove it was delivered",
      body: "A photo or a code, attached to the job, months later.",
    },
  ],
  comparison: {
    caption: "Fleet OS against how dispatch usually works here, and against software built elsewhere",
    columns: ["Fleet OS", "WhatsApp + phone", "Global dispatch tools"],
    rows: [
      { label: "Live map of your riders", values: [true, false, true] },
      { label: "Tracking link in your brand", values: [true, false, true] },
      { label: "GhanaPostGPS addresses", values: [true, true, false] },
      { label: "Cash reconciliation built in", values: [true, false, false] },
      { label: "SMS at Ghanaian rates", values: [true, true, false] },
      { label: "Priced and invoiced in cedis", values: [true, true, false] },
      { label: "Support in your working hours", values: [true, true, false] },
    ],
  },
} as const;

/**
 * The four tiers, from `backend/app/modules/tenants/seed.py`.
 *
 * Prices are GHS, VAT-inclusive, per month. Quoting VAT-inclusive is
 * deliberate (§3.3): Ghana's 2026 rate is 20% once NHIL and GETFund are
 * counted, and a fleet seeing a number that grows by a fifth at checkout has
 * been quoted twice.
 *
 * The cheap tier is cheap because the fleet brings its own provider accounts
 * and takes the free geocoding path — said out loud rather than implied,
 * because it is the honest explanation of the gap and it is also the upsell.
 */
export const pricing = {
  heading: "Priced in cedis, per month",
  lead: "One number, VAT included, on an invoice your accountant can use. Pay by bank transfer — no card that your bank keeps blocking.",
  note: "Every plan includes the live board, dispatch, proof of delivery and branded tracking. What changes is how many riders you run, and whether you bring your own provider accounts or use ours.",
  plans: [
    {
      tier: "starter",
      name: "Starter",
      price: "GH₵600",
      riders: "Up to 10 riders",
      seats: "2 console seats",
      pitch: "For a fleet moving off a WhatsApp list.",
      includes: [
        "Live board, dispatch and proof of delivery",
        "Branded tracking links",
        "GhanaPostGPS and free geocoding",
        "1,000 deliveries included",
        "Email support",
      ],
      excludes: ["You bring your own SMS account", "No API access"],
    },
    {
      tier: "growth",
      name: "Growth",
      price: "GH₵1,500",
      riders: "Up to 40 riders",
      seats: "5 console seats",
      pitch: "For a fleet with customers who want to integrate.",
      includes: [
        "Everything in Starter",
        "Partner API and webhooks",
        "SMS on our account, then passed through at cost",
        "Escalated geocoding on a hard address",
        "5,000 deliveries included",
      ],
      excludes: ["No masked calling", "No WhatsApp messaging"],
      featured: true,
    },
    {
      tier: "pro",
      name: "Pro",
      price: "GH₵4,000",
      riders: "Up to 120 riders",
      seats: "15 console seats",
      pitch: "For a fleet where dispatch is somebody's whole job.",
      includes: [
        "Everything in Growth",
        "Masked calling between rider and recipient",
        "WhatsApp messages as well as SMS",
        "Google-grade address search",
        "Demand heatmap and analytics",
        "20,000 deliveries included",
        "Support in business hours",
      ],
      excludes: [],
    },
    {
      tier: "pro_max",
      name: "Pro Max",
      price: "GH₵9,000",
      riders: "Unlimited riders",
      seats: "Unlimited console seats",
      pitch: "For a fleet running across several cities.",
      includes: [
        "Everything in Pro",
        "60,000 deliveries included",
        "Bring your own Twilio for calls",
        "A named contact",
      ],
      excludes: [],
    },
  ],
  /** The honest bit, and the reason the table above is believable. */
  smallprint: [
    "Prices are VAT-inclusive at Ghana's 2026 rate — 15% VAT plus 2.5% NHIL and 2.5% GETFund, itemised on every invoice so you can reclaim what is reclaimable.",
    "Deliveries over your plan's allowance are charged per delivery, shown on the same invoice.",
    "Billed quarterly by bank transfer. If your finance team withholds tax at source, send the certificate and the invoice settles in full.",
    "Riders already on your roster keep working if you go over your plan's limit. The cap applies when you add somebody new.",
  ],
} as const;

export const faq = {
  heading: "Questions, answered",
  lead: "Anything else, mail us at " + site.supportEmail + ".",
  items: [
    {
      q: "Do you deliver anything yourselves?",
      a: "No. Fleet OS is software. You hold the courier licence, you employ or contract the riders, you set the price your customer pays, and their money goes to you — never through us. We are not a party to any delivery on your system.",
    },
    {
      q: "Will my customers know you exist?",
      a: "No, and that is deliberate. The tracking page carries your name, your colours and your support number; so does the text message that links to it. Once your sender ID is approved, the message comes from your name too.",
    },
    {
      q: "How long does the sender ID take?",
      a: "About four weeks. Ghanaian networks approve alphanumeric sender IDs individually, and they refuse anything resembling a bank or a network. We start the application when you sign, and until it clears your texts go out under a generic ID — never ours. The console shows you exactly where the application stands.",
    },
    {
      q: "How do I pay you?",
      a: "Bank transfer against an invoice, quarterly by default. No card — Ghanaian banks disable international online card payments by default and reset the setting, so building around a card would mean your subscription failing every few months for reasons neither of us controls.",
    },
    {
      q: "What happens to my riders' pay?",
      a: "It stays yours. Fleet OS records shifts and deliveries and gives you a per-rider report and a CSV, and you mark a period paid when you have paid it. No money moves through us in either direction.",
    },
    {
      q: "Can my customers book straight from their own website?",
      a: "Yes, on Growth and above. The Partner API takes a pickup, a drop-off and a recipient, prices the job against your rate card, and webhooks every status change back to their server. Their customers see your brand throughout.",
    },
    {
      q: "What if my internet goes down?",
      a: "Deliveries already in flight keep going — your riders' app talks to us directly, not through your office. When your console comes back, everything that happened while you were away is on the board.",
    },
    {
      q: "Can I try it before signing anything?",
      a: "Yes. There are two design-partner slots, free for 90 days, in exchange for a weekly call and a reference we can name. After 90 days you move onto a paid plan like everybody else.",
    },
  ],
} as const;

export const contactCta = {
  heading: "See your own riders on a screen",
  lead: "Tell us how many riders you run and how jobs reach you today. We will set up a console with your name on it and show you your own operation moving — it takes about a week to go from that call to your first real delivery.",
  note: "Two design-partner slots are open. Support is " + site.supportHours + ".",
} as const;

export const footer = {
  blurb: "Dispatch software for Ghanaian delivery fleets. Your riders, your brand, your licence.",
  columns: [
    {
      title: "Product",
      links: [
        { label: "What it does", href: "/#features" },
        { label: "How it works", href: "/#how-it-works" },
        { label: "Pricing", href: "/pricing" },
        { label: "FAQ", href: "/#faq" },
      ],
    },
    {
      title: "Developers",
      links: [
        { label: "Partner API", href: "/developers" },
        { label: "API reference", href: "/developers/api-reference" },
        { label: "Webhooks", href: "/developers/webhooks" },
        { label: "Dashboard", href: "/developers/dashboard" },
      ],
    },
    {
      title: "Company",
      links: [
        { label: "Contact", href: "/contact" },
        { label: "Support", href: "/contact#support" },
      ],
    },
    {
      title: "Legal",
      links: [
        { label: "Privacy Policy", href: "/privacy" },
        { label: "Terms of Service", href: "/terms" },
      ],
    },
  ],
  socials: [
    { label: "WhatsApp", icon: "whatsapp", href: "https://wa.me/233300000000" },
    { label: "Instagram", icon: "instagram", href: "https://instagram.com/" },
    { label: "X", icon: "x", href: "https://x.com/" },
    { label: "Facebook", icon: "facebook", href: "https://facebook.com/" },
  ],
  madeIn: "Made in Accra",
} as const;
