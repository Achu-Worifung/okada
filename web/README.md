# OkadaDrop — marketing site

The public landing page for OkadaDrop. Next.js 15 (App Router) + React 19 + Tailwind
CSS v4, TypeScript, no runtime dependencies beyond those three.

```bash
npm install
npm run dev        # http://localhost:3000
npm run build      # production build — all routes prerender to static HTML
npm start          # serve the production build
npm run typecheck
```

## Configuration

| Variable | What it does | Default |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | REST base the dashboard and `/track` call | `http://localhost:8000/api/v1` |
| `NEXT_PUBLIC_GOOGLE_MAPS_API_KEY` | Draws the live map on `/track`. **Optional** | unset — no map |

`NEXT_PUBLIC_API_BASE_URL` is the same value the Flutter app takes as
`API_BASE_URL`; `/developers/dashboard` and `/track` are the only routes that
use it. Every other route is static and needs no backend at all.

## The tracking map

`/track` draws the route and the rider's moving dot with the Google Maps JS SDK
— **only if `NEXT_PUBLIC_GOOGLE_MAPS_API_KEY` is set**. Nothing is added to
`package.json` for it: the SDK is fetched at runtime by
`components/tracking/live-map.tsx`, so the site keeps its three dependencies and
`/track` still prerenders to static HTML.

With no key — or a rejected one, or a blocked script — the page renders exactly
what it did before the map existed: the status hero, the stepper, the route card
and the timeline, which already say in words everything the map shows. That is a
supported configuration, not a degraded one, so nothing warns and no empty frame
is left behind. Use a browser key restricted by HTTP referrer; it is public by
nature (it ships in the page), which is why it is scoped to Maps JS only.

The rider's position comes from the public tracking payload
(`rider.lat` / `rider.lng`), which the backend fills in only while that delivery
is in flight and the rider's app is reporting.

## Developer portal

`/developers` is the public rendering of `../backend/docs/PARTNER_API.md`: the
Partner API a business integrates against. Copy lives in
[`content/developers.ts`](content/developers.ts) alongside the marketing copy;
the pages under `app/developers/` lay it out. **When the API changes, edit that
file and the backend doc together** — nothing enforces that they agree.

`/developers/dashboard` is the one interactive surface on the site. It is a pure
client of the API (`lib/api.ts`): a developer registers, mints keys, points
webhooks and reads their delivery activity, with the session token held in
`localStorage` and never sent to the Next server. That keeps the whole site
statically deployable — there are no route handlers and no server secrets.

## Changing content

**All copy lives in [`content/site.ts`](content/site.ts).** Headline, features,
steps, screen captions, benefits, testimonials, FAQ, footer links, store URLs and
contact details are typed exports; the section components lay out whatever they
are given. Adding or removing a feature, step, quote or FAQ entry needs no JSX
changes — the how-it-works rail even derives its column count from the array.

Things you will want to change before launch:

| What | Where |
| --- | --- |
| Domain (canonical URLs, sitemap, OG) | `site.url` in `content/site.ts` |
| App Store / Google Play links | `site.stores` in `content/site.ts` |
| Contact addresses and phone | `site.contactEmail`, `site.supportEmail`, `site.phone` |
| Testimonials | `testimonials` in `content/site.ts` — **currently placeholder text** |
| Legal copy | `app/privacy/page.tsx`, `app/terms/page.tsx` — **needs legal review** |
| Store badge artwork | `components/store-badges.tsx` — see the note in that file |

## The app screens

The phone mockups in the hero and the carousel are the real OkadaDrop UI **rebuilt in
markup** (`components/app-screens.tsx`), not exported bitmaps. They are sharp at
any DPI, cost roughly nothing to download, can't 404, and follow the design
tokens automatically.

The frame sets `container-type: inline-size` and the screen sizes its root font
in `cqw`, so one screen component is correct at any frame width and everything
inside it is expressed in `em`.

To swap in real screenshots later, drop PNGs into `public/screens/` and replace
the entry in the `appScreens` map with an `<Image>`. The alt text already lives
in `content/site.ts` as `screens.items[].alt`.

## Design system

Tokens in [`app/globals.css`](app/globals.css) mirror `../DESIGN.md`, the Flutter
app's system, so the site and the product read as one brand: Signal Green
`#008048` meaning go/live/active only, Hanken Grotesk in one family from 800 down
to 500, flat surfaces separated by hairlines rather than shadows.

The one addition is the **field** ramp — the deep green drench
(`oklch(0.235 0.038 158)`, the brand's own hue) used for the hero, the benefits
section and the closing CTA. The app has no need for it; a marketing surface
does.

Every colour pairing is verified for WCAG AA against **every surface it lands
on**, not just white.

## Motion

No animation library. The page is fully visible by default; an inline script in
`app/layout.tsx` opts the document in to reveal animations only when JS is
running and `prefers-reduced-motion` is not set, and `components/scroll-reveal.tsx`
takes over after hydration. If either step fails, the page reverts to fully
visible rather than shipping blank. Every animation has a reduced-motion
fallback.

## Accessibility

Verified in-browser: no contrast failures at 390px or 1440px on any page
(including opened FAQ panels), tap targets ≥44px, one `h1`, labelled landmarks,
keyboard-operable carousel, native `<details>` FAQ that works with JS disabled,
and visible focus rings tuned for both the light and drenched surfaces.
