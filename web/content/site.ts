/**
 * Every word on the marketing site lives here.
 *
 * Edit this file to change copy; no JSX needs touching. Section components
 * read from these exports and lay out whatever they're given, so adding or
 * removing a feature / step / quote / question just works.
 */

export const site = {
  name: "OkadaDrop",
  /** Used for canonical URLs, sitemap and Open Graph. Point this at the real domain. */
  url: "https://okadadrop.com",
  tagline: "Okada package delivery across Accra.",
  description:
    "OkadaDrop puts your package on the back of a verified okada in minutes. Fixed price before you book, live status the whole way, and payment by cash or Mobile Money.",
  /** Replace with the real store listings once the apps are published. */
  stores: {
    /**
     * THE PRE-LAUNCH SWITCH. While this is false the store badges read "Coming
     * soon" and are not links — a badge that says "Download on the App Store"
     * and lands you on Apple's front page is a promise the site can't keep, and
     * it competes with the waitlist for the same click.
     *
     * Set to true on the day the apps are actually published, in the same edit
     * that replaces the two placeholder URLs below with the real listings.
     */
    published: false,
    appStore: "https://apps.apple.com/",
    googlePlay: "https://play.google.com/store/apps",
  },
  contactEmail: "hello@okadadrop.com",
  supportEmail: "support@okadadrop.com",
  phone: "+233 30 000 0000",
  address: "Osu, Accra, Ghana",
} as const;

/**
 * Primary nav. Hrefs are root-relative (`/#features`, not `#features`) so the
 * same bar works from the docs and legal pages, where a bare fragment would
 * point at an anchor that isn't on the page.
 */
export const nav = [
  { label: "Features", href: "/#features" },
  { label: "How it works", href: "/#how-it-works" },
  { label: "The app", href: "/#screens" },
  { label: "FAQ", href: "/#faq" },
  { label: "Track", href: "/track" },
  { label: "Sell", href: "/seller" },
  { label: "Developers", href: "/developers" },
] as const;

export const hero = {
  status: "Live in Accra",
  headline: ["Send it across town.", "Watch it the whole way."],
  lead: "OkadaDrop puts your parcel on the back of a verified okada in minutes. You see the price before you book, the rider on the map the whole time, and you pay with cash or Mobile Money.",
  proof: [
    "Free to download",
    "Every rider verified",
    "Price fixed before you book",
  ],
  /** The live status rail across the bottom of the hero — the app's real delivery states. */
  rail: [
    { label: "Finding a rider", detail: "8s" },
    { label: "On the way to you", detail: "4 min" },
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
  heading: "Built for the way Accra actually moves",
  lead: "Every part of OkadaDrop is shaped by one thing: knowing where your parcel is, and trusting the person carrying it.",
  /** The two lead features get their own larger tiles; the rest sit in a row beneath. */
  lead_features: [
    {
      id: "live",
      icon: "route",
      title: "Live status, not guesswork",
      body: "Finding a rider, on the way, in transit, delivered — every change lands on your phone the moment it happens. You never have to wonder whether the app is stuck.",
    },
    {
      id: "price",
      icon: "receipt",
      title: "The price is the price",
      body: "Fare is worked out from the real distance and shown before you confirm. No surge, no haggling at the door, no surprise at drop-off.",
    },
  ] satisfies Feature[],
  supporting: [
    {
      id: "pay",
      icon: "wallet",
      title: "Cash or Mobile Money",
      body: "MTN, Telecel and AirtelTigo, or plain cash on delivery. Whatever your recipient actually has on them.",
    },
    {
      id: "riders",
      icon: "shield",
      title: "Riders you can check",
      body: "Name, photo, plate number and rating, on screen before the bike arrives. Call them from inside the app.",
    },
    {
      id: "data",
      icon: "signal",
      title: "Works on a weak signal",
      body: "Lean screens and small updates. OkadaDrop keeps working on one bar and doesn't burn through your bundle.",
    },
  ] satisfies Feature[],
};

export const howItWorks = {
  heading: "Four steps, about a minute",
  lead: "From opening the app to a rider on the way.",
  steps: [
    {
      title: "Set pickup and drop-off",
      body: "Type an address or drop a pin. OkadaDrop remembers the places you use most.",
    },
    {
      title: "See your price",
      body: "Pick a package size and get the fare, the distance and the arrival window up front.",
    },
    {
      title: "A rider accepts",
      body: "The nearest available okada takes the job, usually in seconds. Their details appear straight away.",
    },
    {
      title: "Follow it to the door",
      body: "Watch the bike move on the map and get a confirmation the moment it's handed over.",
    },
  ],
} as const;

/**
 * Screens shown in the carousel. `screen` maps to a rendered component in
 * components/app-screens/index.tsx — swap that mapping for <Image> if you'd
 * rather ship real exported screenshots.
 */
export const screens = {
  heading: "The whole delivery, on one screen",
  lead: "Booking, price, rider and live position — no flicking between tabs to work out what's going on.",
  items: [
    {
      screen: "home",
      title: "Start a delivery",
      caption: "Recent places up front, so a repeat run takes two taps.",
      alt: "The OkadaDrop home screen. Pickup is set to Osu, Oxford Street, the destination field is empty, and three recent places are listed below: Madina Market, Accra Mall and Mum's house.",
    },
    {
      screen: "route",
      title: "Route and price",
      caption: "Distance, arrival window and fare, before you commit to anything.",
      alt: "The route screen. A map shows the line from Osu to Madina, 7.4 km, arriving about 24 minutes after pickup. Package size Small and pickup time Now are selected, and the fixed fare reads GHS 24.00.",
    },
    {
      screen: "pay",
      title: "Confirm and pay",
      caption: "Mobile Money or cash, chosen per delivery.",
      alt: "The confirm and pay screen. Pickup Osu, drop-off Madina Market for Naa Adjeley. MTN Mobile Money ending 4821 is selected over Cash, with a note for the rider, and the button reads Confirm, GHS 24.00.",
    },
    {
      screen: "tracking",
      title: "Live tracking",
      caption: "The rider's position and the current state of the delivery.",
      alt: "The live tracking screen. The rider's green marker is moving along the route on the map. The delivery is In transit, arriving 10:47, with Rider found and Picked up already complete and Delivered still to come. Yaw Ofori, plate GR 4821-22, rated 4.9, can be called from the screen.",
    },
    {
      screen: "delivered",
      title: "Delivered",
      caption: "Handover confirmed, receipt saved, rider rated.",
      alt: "The delivered screen. A green tick confirms the package was handed to Naa Adjeley at 10:46 at Madina Market. The receipt shows Osu to Madina, 27 minutes, GHS 24.00 paid by Mobile Money, and the rider has been rated four stars.",
    },
  ],
} as const;

export const benefits = {
  heading: "The alternatives all ask you to trust something you can't see",
  lead: "Sending a parcel across Accra usually means calling a rider you half know, putting it in a taxi and hoping, or queuing at a courier office for a next-day promise. OkadaDrop replaces all three.",
  points: [
    {
      title: "You know the price before it leaves",
      body: "Not after, and not after a negotiation at the door.",
    },
    {
      title: "You know who has it",
      body: "A named, verified rider with a plate number — not an anonymous stranger.",
    },
    {
      title: "You know where it is",
      body: "A moving pin on a map beats a phone call that goes unanswered.",
    },
    {
      title: "You know when it lands",
      body: "Confirmation the second it changes hands, with a receipt you can keep.",
    },
  ],
  comparison: {
    caption: "How OkadaDrop compares with the usual ways of sending a parcel in Accra",
    columns: ["OkadaDrop", "Taxi drop", "Courier office"],
    rows: [
      { label: "Price known before it leaves", values: [true, false, true] },
      { label: "Live position on a map", values: [true, false, false] },
      { label: "Verified, rated rider", values: [true, false, true] },
      { label: "Mobile Money accepted", values: [true, false, false] },
      { label: "Arrives same hour", values: [true, true, false] },
    ],
  },
} as const;

/**
 * The pre-launch waitlist.
 *
 * OkadaDrop serves three different people and they are not waiting for the same
 * thing — a buyer wants the app open, a seller wants their shop live, a rider
 * wants work on day one. So the role isn't a dropdown appended to a form: it
 * picks the promise the section makes, and it is the first thing asked.
 *
 * THESE PERKS ARE COMMITMENTS. Every line below is something a real person will
 * hold us to on launch day. Check each one with whoever owns the budget and the
 * rider ops before this goes live, and delete any we can't keep.
 */
export const waitlist = {
  heading: "Be first when we go live",
  note: "Takes 30 seconds. No spam — only your launch invite.",
  fine_print: "Your details stay private and are never shared or sold.",
  submit: "Reserve my spot",
  // Where they'll be active. One optional field for everyone — we open city by
  // city, so knowing the area shapes what order we open in and which zone a
  // rider's invite is for.
  location: {
    label: "Your area (optional)",
    placeholder: "e.g. Osu, Accra",
  },
  // Only sellers see this. The ids are the marketplace's own store categories —
  // they must stay in step with the backend `StoreCategory` enum, since that is
  // what a signed-up shop is filed under on launch day.
  categories: {
    legend: "What will you sell?",
    hint: "Pick all that apply.",
    options: [
      { id: "restaurant", label: "Restaurant" },
      { id: "grocery", label: "Grocery" },
      { id: "pharmacy", label: "Pharmacy" },
      { id: "electronics", label: "Electronics" },
      { id: "fashion", label: "Fashion" },
      { id: "home", label: "Home" },
      { id: "other", label: "Other" },
    ],
  },
  roles: [
    {
      id: "buyer",
      label: "I'll be buying",
      tab: "Buyer",
      lead: "Shop from stores across Accra and have it on a bike the same hour. Join the waitlist and you're in before the app opens to everyone.",
      perks: [
        {
          strong: "First through the door",
          rest: "— your account works before public launch",
        },
        {
          strong: "Every rider verified",
          rest: "with a Ghana Card, licence and plate before your first order",
        },
        {
          strong: "Shape the product",
          rest: "— early buyers tell the team what to build next",
        },
        {
          strong: "A WhatsApp message",
          rest: "the moment we open. Nothing else, ever",
        },
      ],
    },
    {
      id: "seller",
      label: "I'll be selling",
      tab: "Seller",
      lead: "Set your shop up now and open with customers already there. No more arranging riders on WhatsApp and chasing them for a delivery you can't see.",
      perks: [
        {
          strong: "Your shop live on day one",
          rest: "— we help you load your catalogue before launch",
        },
        {
          strong: "Founding seller placement",
          rest: "in browse and search while the marketplace is small",
        },
        {
          strong: "Delivery you don't arrange",
          rest: "— mark an order ready and a verified rider comes for it",
        },
        {
          strong: "Shape the product",
          rest: "— early sellers talk to the team directly",
        },
      ],
    },
    {
      id: "rider",
      label: "I'll be riding",
      tab: "Rider",
      lead: "Bring your bike and your licence. Jobs come to your phone with the fare and the distance shown up front, and you get paid to Mobile Money.",
      perks: [
        {
          strong: "First pick of your zone",
          rest: "— early riders choose where they run",
        },
        {
          strong: "Verification done early",
          rest: "so you're earning the day we open, not filling in forms",
        },
        {
          strong: "The fare before you accept",
          rest: "— distance, pickup and pay, on every offer",
        },
        {
          strong: "Paid to Mobile Money",
          rest: "— MTN, Telecel or AirtelTigo",
        },
      ],
    },
  ],
} as const;

export type WaitlistRole = (typeof waitlist.roles)[number]["id"];
export type StoreCategory = (typeof waitlist.categories.options)[number]["id"];

export const faq = {
  heading: "Questions, answered",
  lead: "Anything else, mail us at " + site.supportEmail + ".",
  items: [
    {
      q: "Which parts of Accra does OkadaDrop cover?",
      a: "OkadaDrop runs across Greater Accra — Osu, Labone, East Legon, Madina, Tema, Achimota, Dansoman and everywhere between. If both your pickup and drop-off are inside the zone, you can book. Enter an address in the app and it will tell you straight away.",
    },
    {
      q: "How much does a delivery cost?",
      a: "Fares are worked out from the real road distance and the package size, and the full amount is shown before you confirm. There's no surge pricing and no separate booking fee. A typical cross-town run — say Osu to Madina — sits in the GHS 20–35 range.",
    },
    {
      q: "What can I send?",
      a: "Anything a rider can carry safely on a bike: documents, phones and laptops, food, medicine, market shopping, spare parts, small appliances. OkadaDrop doesn't carry cash, live animals, or anything illegal, hazardous or fragile beyond what a bike can protect.",
    },
    {
      q: "How do I pay?",
      a: "Mobile Money — MTN, Telecel or AirtelTigo — or cash to the rider on delivery. You choose per delivery at the confirmation step, and the receipt is saved in the app either way.",
    },
    {
      q: "How are riders vetted?",
      a: "Every rider is verified with a Ghana Card, a valid licence and their registered plate before they can accept a single job. Their name, photo, plate and rating show on your screen as soon as they accept, and every delivery is rated afterwards.",
    },
    {
      q: "What if something goes wrong?",
      a: "You can cancel free of charge until a rider accepts, and reach the rider directly from the tracking screen at any point. If a delivery goes wrong, contact support from the app and we'll investigate the specific trip — every one has a full record attached.",
    },
    {
      q: "Can I ride for OkadaDrop?",
      a: "Yes. The OkadaDrop app has a rider mode. You'll need a working motorbike, a valid licence, your Ghana Card and a smartphone. Sign up in the app and choose 'I want to deliver' to start verification.",
    },
  ],
} as const;

export const downloadCta = {
  heading: "Your next delivery is about a minute away",
  lead: "Download OkadaDrop, set two addresses, and watch it go. Free to download, and you only pay for what you send.",
  // Sits directly under the store badges, so it has to agree with them. Put
  // "Available on iPhone and Android" back when `site.stores.published` is true.
  note: "Coming to iPhone and Android. Ghana first.",
} as const;

export const footer = {
  blurb: "Peer-to-peer okada package delivery, built in Accra for Accra.",
  columns: [
    {
      title: "Product",
      links: [
        { label: "Features", href: "/#features" },
        { label: "How it works", href: "/#how-it-works" },
        { label: "The app", href: "/#screens" },
        { label: "Track a package", href: "/track" },
        { label: "Sell on OkadaDrop", href: "/seller" },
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
        { label: "Ride with OkadaDrop", href: "/contact#riders" },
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

export type IconName =
  | "route"
  | "receipt"
  | "wallet"
  | "shield"
  | "signal"
  | "pin"
  | "package"
  | "clock"
  | "check"
  | "arrowRight"
  | "plus"
  | "copy"
  | "key"
  | "code"
  | "bolt"
  | "alert"
  | "mail"
  | "logout"
  | "chevronDown"
  | "chevronLeft"
  | "chevronRight"
  | "phone"
  | "star"
  | "bike"
  | "grid"
  | "users"
  | "refresh"
  | "search"
  | "whatsapp"
  | "instagram"
  | "x"
  | "facebook";
