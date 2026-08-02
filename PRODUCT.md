# Product

## Register

product

## Platform

android

## Users

Everyday people in Accra (and Ghanaian cities broadly) who need something moved
across town **now** — a forgotten document, a market purchase, a parcel to a
relative. Two roles:

- **Senders** book an okada (motorbike) rider to pick up and deliver a package,
  pay by Cash or Mobile Money, and watch it move in real time. They are often on
  the street, on their own phone, on **intermittent and expensive mobile data**.
- **Riders** accept jobs, navigate pickup → dropoff, and advance the delivery
  through its lifecycle. (Rider app is an early shell; sender flow is end-to-end.)

The job to be done: *get my package there fast, and let me trust that it's
actually happening.* The core anxiety is handing a physical thing to a stranger;
the product's job is to make that feel fast, legible, and safe.

## Product Purpose

OkadaDrop is a peer-to-peer package delivery service: it matches senders with okada
riders for same-city courier runs, prices the fare server-side by distance,
handles Cash / Mobile-Money settlement, and streams live delivery status
(finding rider → on the way → in transit → delivered) over a WebSocket.

Success looks like: a sender books in under a minute, always knows where their
package is, and never wonders whether the app is stuck or the rider is real.
Speed and live legibility are the product, not decoration.

## Brand Personality

**Fast, energetic, in-motion.** OkadaDrop moves at okada speed — flows are snappy,
transitions carry momentum, and the interface conveys that things are *happening*
right now. Three words: **quick, alive, dependable.** Energy is never chaos: the
motion is confident and purposeful, and underneath the speed the app stays
reassuring, because it's carrying someone's stuff across the city.

Voice: direct, plain, human. Short verbs. No jargon, no hype.

## Anti-references

- **Generic ride-hail clone.** No stock Uber/Bolt template look — no default
  black-and-yellow, no undifferentiated "map with a pin and a bottom sheet" that
  could be any hailing app. OkadaDrop is delivery, and it should look like itself.
- **Crypto / fintech flashy.** No dark neon gradients, no glassmorphism, no
  "disruption" hype energy. Gradient text and decorative glass are banned.
- **Corporate / enterprise cold.** No sterile blue-gray SaaS-dashboard feel.
  This is for everyday people on the street, not office workers at a desk.
- **Cluttered & cheap.** No cramped, ad-heavy, low-trust classifieds look. White
  space and clear hierarchy are trust signals here, not luxuries.

## Design Principles

1. **Speed you can feel.** Every flow should feel fast — minimal steps, instant
   feedback, motion that conveys momentum rather than delays it. The interface
   keeps pace with the okada.
2. **Live status is the hero.** The most important thing on screen is almost
   always *where is my package right now.* Make state changes obvious, animated,
   and impossible to miss; never let the user wonder if it's stuck.
3. **Trust through clarity.** Handing a stranger your package is the core
   anxiety. Legible hierarchy, honest states, and calm confirmation earn trust —
   clutter and ambiguity destroy it.
4. **Built for real conditions.** Users are on intermittent, expensive data.
   Lean assets, graceful loading and offline states, and no reliance on heavy
   network round-trips for the interface to feel responsive.
5. **Plain and human.** Direct verbs, everyday language, obvious affordances.
   The app should be legible to someone using it for the first time.

## Accessibility & Inclusion

- Target **WCAG 2.1 AA**: body text ≥ 4.5:1 contrast, large text ≥ 3:1. The
  green primary (`#008048`) and the danger red (`#D03430`) now clear 4.5:1 in
  both directions — as fills carrying a label, and as small text themselves.
  Verify every colour against **every surface it lands on**, not just white: the
  soft off-white fills cost ~0.4 of ratio, which is where the greys drifted
  under AA before. Both schemes are covered by tests in `test/theme_test.dart`.
- Design for **outdoor daylight legibility** — high contrast, no low-contrast
  gray-on-tinted-white body text.
- Honor **reduced motion**: the brand leans on motion for energy, so every
  meaningful animation needs a reduced-motion fallback (crossfade or instant).
  Motion must never gate content visibility or block understanding of status.
- Don't encode status by **color alone** (live delivery states) — pair color
  with label, icon, and position for color-blind users.
- Keep tap targets ≥ 44px and flows legible to **first-time / mixed-literacy
  users**: clear labels beside icons, simple language, forgiving inputs.
