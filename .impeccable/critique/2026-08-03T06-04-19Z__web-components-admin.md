---
target: region broadcast and launch pay routes in the admin
total_score: 21
p0_count: 2
p1_count: 3
timestamp: 2026-08-03T06-04-19Z
slug: web-components-admin
---
Method: dual-agent (A: a25832b37ae39dfee · B: a29d8551280621cf1)

Target: the Regions, Broadcast, and Launch pay tabs of the `/admin` console
(`web/components/admin/{regions,broadcast,settings}-panel.tsx`), plus their shell
(`console.tsx`) and shared primitives (`ui.tsx`).

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 2 | Regions and Launch pay never re-fetch after mount; recipient count is unknowable until after send |
| 2 | Match System / Real World | 3 | Copy is the strongest thing here; docked for "Send to accra central" and four names for one concept |
| 3 | User Control and Freedom | 1 | Zero confirmation on all three irreversible actions; no undo, no recall, no send history; tab is component state so Back exits the console |
| 4 | Consistency and Standards | 2 | Chevron-less `<select>`; two error vocabularies in one file; a two-step confirm pattern exists in three places in this repo and is used in none of the three new tabs |
| 5 | Error Prevention | 2 | Good client validation, wiped out by no confirm on the money actions and *no warning at all* on the hourly-pay OFF transition |
| 6 | Recognition Rather Than Recall | 2 | Preview and shift-cost hint are exemplary; platform default cap is invisible *and* misreported; previous rate never shown while editing |
| 7 | Flexibility and Efficiency | 1 | No `<form>` in any of the three panels, so Enter submits nothing; no shortcuts, no URL deep-link, no bulk edit |
| 8 | Aesthetic and Minimalist Design | 3 | Genuinely restrained and uncluttered — but `Panel`'s `<h2>` renders at 16px, same size as the paragraph under it, and the console now has two heading scales |
| 9 | Error Recovery | 2 | A swallowed regions fetch renders the false statement "No regions exist yet"; a timed-out broadcast gives no guidance on whether it partially landed |
| 10 | Help and Documentation | 3 | Inline hints *are* the docs and they're above average; nothing tells the operator that actions are unattributable and unlogged |
| **Total** | | **21/40** | **Acceptable — significant improvements needed** |

The distribution is the diagnostic, not the total. Craft scores (2, 8, 10) are solid;
safety scores (3, 5, 7) are the floor. This is a well-made tool that has not been
made safe.

## Anti-Patterns Verdict

**Does this look AI-generated? No.** It passes every shared absolute ban and all but
one product-register ban, and it carries domain reasoning that generated filler
doesn't produce.

**LLM assessment.** Clean on: side-stripe borders, gradient text, glassmorphism, the
hero-metric template, identical card grids, numbered section markers, decorative
motion, display fonts in UI labels, saturated inactive states, modal-as-first-thought.
The single uppercase-tracked label ("Preview", `broadcast-panel.tsx:169`) is the
house label token used once, functionally — consistency, not scaffolding.

Two product-register violations:
- **Reinvented standard affordance.** `developers/ui.tsx:84` — `<select>` with
  `appearance-none` and no replacement chevron. Used for the Audience picker at
  `broadcast-panel.tsx:111`, the most consequential control on that screen. It
  renders as a text input with text in it.
- **Inconsistent component vocabulary**, three counts: the refresh button at
  `regions-panel.tsx:60-72` is a third hand-copy of the one already inside
  `ui.tsx:235-247` (`RefreshBar`) and `drivers-panel.tsx:145-152`; two error
  vocabularies inside one file (`<Notice tone="error">` at `regions-panel.tsx:53`
  vs bare red `<p role="alert">` at `:249` and `:377`); Orders uses `RefreshBar`,
  Regions rolls its own, Settings has none.

The tell an operator fluent in Linear/Stripe would actually catch isn't aesthetic:
**rejecting one driver's ID photo is a two-step confirm (`drivers-panel.tsx:534-561`),
and pushing an unrecallable notification to every user on the platform is one click.**

**Deterministic scan.** `detect.mjs` exit 2, 10 files scanned, **8 findings — none of
them in the three target files.** All `advisory` severity: 6 `design-system-font-size`
(`console.tsx:216`, `drivers-panel.tsx:501`, `orders-panel.tsx:239`, `ui.tsx:138`,
`globals.css:476,628`), 2 `design-system-radius` (`globals.css:147,531`). All
pre-existing. A breadth run over all of `web/` (63 files, 27 findings) confirmed the
detector genuinely parses `.tsx` — this is a real clean result for the new code, not
a silent zero-file scan.

One detector false positive: `broken-image` at `admin-api.ts:241,244` matches
`<img>` inside a JSDoc comment, not markup.

**Contrast — computed, not eyeballed.** Every pair the three panels actually render
PASSES WCAG AA. Amber callout `#8a5e13` on `#fbf1de` = 5.08:1. Error `#a3211e` on
`#fdf3f2` = 6.90:1. `tint-ink` on `tint` = 4.84:1. White on `signal` at 11px/800 =
5.02:1. `muted`/`secondary` on `soft` = 4.64–4.66:1 — passing, but the narrowest
margins in the system. The one sub-threshold value is the region fill bar
`bg-[#c8871b]` on `bg-soft` at ~2.7:1 (`regions-panel.tsx:220`), under the 3:1
non-text minimum — harmless only because the "Full" pill carries the meaning
independently.

**Visual overlays: none.** The browser extension was not connected, so no page was
rendered, no script was injected, and no console output was read. Everything here
comes from source reading and hand-computed contrast. `npx tsc --noEmit` passes clean.

## Overall Impression

The craft is real and the copy is better than most shipped ops tools. What's missing
is proportionality: the interface applies the same visual and interaction weight to
"rename a region" and "start paying every rider on the platform by the hour." Three
irreversible, unattributable, platform-wide actions each sit behind a single
`Save changes` / `Send` button, in a console authenticated by one shared key in
localStorage with no audit log.

The single biggest opportunity is not new design — it's **reusing the confirm pattern
this codebase already has** and putting the numbers that are already in memory in
front of the operator before the click, not after.

## What's Working

**1. `settings-panel.tsx:161` — the shift-cost hint.** `A rider on an 8-hour shift
earns GHS 96.00 in wages`, recomputed live as you type. This translates an abstract
per-hour rate into the unit an operator actually reasons about, and it catches the
decimal-place typo — the most likely and most expensive mistake on the screen —
*before* the click, without ever firing a validation error. It does work a confirm
dialog structurally cannot: a dialog asks "are you sure about GHS 120?" and gets a
yes; this says "that's GHS 960 a shift," and they stop.

**2. `regions-panel.tsx:227-236` — status as three words, not three colours.**
"Accepting" / "Full" / "Closed" as a text pill. Readable in grayscale and by a
screen reader, and it distinguishes *full* from *closed* — operationally different
causes of "why can't riders sign up in Tema?". Most dashboards ship a coloured dot
and make the operator learn the legend.

**3. `ui.tsx:269-317` — the Toggle.** Both assessments independently landed on this
as the best-implemented control in the set: real `<button role="switch">` with
`aria-checked`, a genuine `<label htmlFor>`, `aria-describedby` pointing at a real
hint id, and — unlike every text input in these files — no `focus:outline-none`, so
it keeps the site's 2px focus ring.

## Priority Issues

### [P0] No confirmation on any irreversible action — and the pattern already exists

**What.** `broadcast-panel.tsx:189` sends an unrecallable push + inbox message to
potentially every user on one click. `settings-panel.tsx:177` starts or stops
platform-wide hourly wages on one click. The amber warning at `settings-panel.tsx:166`
is gated on `enabled && !saved?.hourly_pay_enabled` — **ON-transition only**. Turning
hourly pay *off* cuts every rider's income and stops them clocking shifts, and the UI
says nothing until the green success notice arrives after the fact.

This repo already ships a house two-step inline confirm in three places:
`developers/key-card.tsx:97-128` (whose comment explicitly says "a two-step inline
confirm rather than a `confirm()` dialog"), `developers/billing-panel.tsx:141-190`,
and `drivers-panel.tsx:534-561`.

**Why it matters.** Real money to real people, immediately, with no recall, under a
shared key with no audit log — so a mis-click can't even be attributed afterwards,
let alone undone.

**Fix.** Reuse `key-card.tsx`'s pattern; no modal, no new component. Broadcast:
primary swaps to `Yes, send to 4,182 people` / `Cancel` with the consequence line
revealed below. Launch pay OFF: symmetric amber callout mirroring `:167-174` —
"Every rider goes back to per-delivery pay and can't clock a shift. Shifts already
open finish and still pay." Launch pay ON and rate changes beyond ±25%: same swap.

**Suggested command:** `/impeccable harden`

### [P0] Recipient count is unknowable before send — and it's one prop away

**What.** `broadcast-panel.tsx:68-71` builds an audience *label*, never a count. The
region option shows `${r.name} · ${r.rider_count} riders` (`:129`) — so the count is
shown for the *lowest*-blast-radius target and hidden for the three larger ones.
Meanwhile `console.tsx:38` holds `overview` with `total_users`, `total_senders`,
`total_riders`, polled every 15s, and `:186` passes only `adminKey` and `onAuthError`
into `BroadcastPanel`.

**Why it matters.** "Send to everyone on the platform" is an abstraction. "Send to
4,182 people" is a decision. The operator cannot calibrate the risk of an action
whose scale is withheld until after it's irreversible.

**Fix.** Pass `overview` into `BroadcastPanel`; map target → count; render it under
the Audience select and inside the P0 confirm label.

**Suggested command:** `/impeccable harden`

### [P1] Focus rings are stripped from every text input in all three panels

**What.** `globals.css:144-148` defines a site-wide `:focus-visible { outline: 2px
solid var(--color-signal); outline-offset: 3px }`. Every input in the target files
overrides it with `focus:outline-none` and no `focus-visible:` counterpart:
`regions-panel.tsx:267,287,394,411,427`; `broadcast-panel.tsx:146,162`;
`settings-panel.tsx:156`; plus the shared `ui.tsx:174` (SearchInput) and
`drivers-panel.tsx:543`. The shared `Field`/`Select` primitives go further and add
`focus-visible:outline-none` explicitly (`developers/ui.tsx:44,84`). Because Tailwind
v4 layers utilities after base, the utility wins regardless of specificity.

What remains as the sole keyboard-focus indicator across a nine-field surface is a
1px border-colour change from `#e6e8eb` to `#008048`. Buttons in the same files carry
no override and correctly keep the 2px ring — so focus feedback is inconsistent
*within a single form*.

**Why it matters.** A keyboard-only operator navigating nine fields has a hairline hue
shift as their only position signal, on the screen where they set platform-wide pay.

**Fix.** Replace `focus:outline-none` with `focus-visible:outline-none
focus-visible:ring-2 focus-visible:ring-signal`, or simply drop the override and let
the global ring apply. One fix in `developers/ui.tsx` covers the whole dashboard.

**Suggested command:** `/impeccable audit`

### [P1] Regions and Launch pay never refresh, under a shared key with last-write-wins

**What.** `console.tsx:103-105` loads settings once per unlocked session, updating only
via `onSaved`. `settings-panel.tsx` has no refresh affordance at all.
`PATCH /admin/settings` (`admin/router.py:112-118`) has no concurrency check —
`platform/service.py:24-32` reads, mutates, flushes.

**Why it matters.** One shared secret means "two operators" is the normal case, not
the edge case. Operator A turns hourly pay on; Operator B, whose console has shown
"Off" since morning, adjusts the rate and silently reverts A. Nothing is logged.
Meanwhile Orders and Overview *do* poll, which teaches the operator this console is
live — a mental model that is false on exactly the two tabs where staleness costs
money.

**Fix.** Re-fetch on tab activation and window focus; show "read at HH:MM" the way
`RefreshBar` already does (`ui.tsx:230-234`). Longer term, return `updated_at` and
reject a PATCH whose base is stale.

**Suggested command:** `/impeccable harden`

### [P1] The tab pattern is half-implemented ARIA, and it just doubled in size

**What.** `ui.tsx:107-147` declares `role="tablist"` / `role="tab"` / `aria-selected`
but has no `aria-controls`, no id pairing, no `role="tabpanel"` (the content wrapper
at `console.tsx:163` is a bare `<div>`), no roving `tabIndex`, no Arrow/Home/End
handling. Tabs are `h-10` = 40px, under the 44px floor PRODUCT.md sets. Badges render
as bare numerals with no accessible text. The bar went from 3 tabs to 6 — the
console's only navigation decision point now exceeds the ≤4 working-memory limit,
with no grouping separating the two read tabs from the four write tabs.

**Why it matters.** A partial ARIA tab pattern is worse than plain buttons: it
promises a screen reader an interaction model that doesn't exist. At 3 tabs a
keyboard user tolerated tabbing through; at 6 they won't.

**Fix.** Pair `id`/`aria-controls`, add `role="tabpanel" tabIndex={-1}
aria-labelledby`, implement roving tabindex + Arrow/Home/End, bump to `h-11`, give
badges an `aria-label`. Separately, consider grouping monitoring vs. configuration.

**Suggested command:** `/impeccable audit`

### [P2] Two truth bugs in the region cap field

**What.** `regions-panel.tsx:284` renders
`placeholder={`Platform default (${region.rider_cap})`}`. But `rider_cap` is the
*effective* cap — `regions/service.py:38-51` returns the override when one exists.
The placeholder is only visible when the operator clears the field, i.e. exactly when
they're reverting to the default, and at that moment it reports the default as the
override they just deleted. Second: the real `settings.default_region_rider_cap` is
exposed by no endpoint, so `:290` "Leave blank to follow the platform default" names a
number the operator has no way to learn.

**Why it matters.** Region caps silently gate rider signup. An operator reverting to
the default believing it's 5 when it's 50 has quietly changed platform capacity and
gets no feedback until riders start or stop joining.

**Fix.** Add `default_region_rider_cap` to `PlatformSettingsRead`; render a static
"Platform default: 50" hint; make the placeholder just "Platform default".

**Suggested command:** `/impeccable clarify`

### [P2] Broadcast reports a network failure as "no regions exist"

**What.** `broadcast-panel.tsx:52-55` catches and discards any non-403 error from the
regions fetch. `:119-122` then keys purely off `regions.length === 0` and renders "No
regions exist yet — add one under Regions first." That's what the operator sees during
initial load *and* after any network failure — on the intermittent Accra connections
PRODUCT.md describes, the common path, not the rare one. Related: `sent` (`:45`) is
only cleared inside `send()`, so a previous "Sent to 412 people." stays pinned above a
fresh draft indefinitely.

**Fix.** Track `"loading" | "ready" | "failed"` and render three distinct messages
with a retry on the failed branch. Clear `sent` on any field edit.

**Suggested command:** `/impeccable harden`

## Persona Red Flags

**Alex (impatient power user).** Enter submits nothing anywhere — none of the three
panels is a `<form>` (`regions-panel.tsx:374`, `broadcast-panel.tsx:110`,
`settings-panel.tsx:128` are all `<div>`), so every save is a mouse round-trip, and
there's no ⌘↵ on the composer. Six tabs, Tab key only — no arrow-key nav, no ⌘1..6.
No URL state (`console.tsx:40` is `useState`), so he can't bookmark Broadcast, can't
link a colleague to it, and every refresh dumps him on Overview. Changing three region
caps is three expand → edit → Save → collapse cycles with no bulk edit, search, or
sort. The two tabs he'd leave open (Regions, Launch pay) are the two that don't poll.
And `developers/ui.tsx:124` replaces the button's children with "Working…", erasing
"Send to all riders" at the exact second he's second-guessing himself.

**Sam (screen reader + keyboard only).** The tab pattern lies to him: `role="tab"`
with no `aria-controls`, and the panel has no `role="tabpanel"` — he hears "Broadcast,
tab, 5 of 6, selected", then arrow keys do nothing. Focus rings are stripped on all
nine inputs (see P1). A *successful* region save just closes the row
(`regions-panel.tsx:176`) — no live region, no focus return, so he can't tell a save
from a no-op, while errors *are* announced. The region row header's accessible name
concatenates to "Accra Central accra-central 12 / 20 riders Accepting", reading the
raw slug aloud and announcing "/" as "slash". Region capacity is `hidden ... sm:block`
(`:209`) with nothing replacing it in the expanded panel, so under 640px there is no
accessible route to "how full is this region". The character counter
(`broadcast-panel.tsx:199-205`) is not `aria-live` and not `aria-describedby`-linked,
so `maxLength` silently swallows keystrokes with no warning. Touch targets under 44px:
Toggle track 28px, refresh/New region/pager/chips at `h-9` (36px), tabs at `h-10`
(40px), and the bare-text Cancel/Discard/View links with no height class at all.

**Ama (Accra ops lead, on a phone, on 3G, mid-shift — project-derived).** A timed-out
broadcast is unrecoverable: `admin-api.ts:71-77` turns a network failure into
`ApiError(status 0)`, rendered as a generic red notice. She cannot distinguish "never
arrived" from "committed, response lost." There's no idempotency key on
`POST /admin/notifications`, no send history to check, and no copy telling her not to
retry — so the natural move, hitting Send again, double-pushes the platform. She can't
see how full any region is: the count *and* the fill bar are `hidden ... sm:block`
(`regions-panel.tsx:209`), which makes the Regions tab unable to answer the question
it exists for on her device. `settings-panel.tsx:92-98` swaps the whole panel for a
centred line of text on every visit, so on 3G she gets a second of blank then a
layout snap on the tab where she's about to touch a money switch. And
`type="number" step="0.5"` (`:147`) means a stray scroll or fat-fingered stepper
changes platform-wide hourly pay with no confirm behind it.

## Minor Observations

- **One Green Rule violation:** `broadcast-panel.tsx:173` — `bg-signal text-white` on
  the preview's icon tile. Decoration mimicking an app icon; not an action, selection,
  or live status. Use `bg-tint`/`text-tint-ink`, or ink.
- **One-Shadow Rule violations (2):** `ui.tsx:132` `shadow-sm` on the active tab and
  `ui.tsx:310` `shadow-sm` on the toggle knob. DESIGN.md permits exactly one shadow.
- **Green check on a no-op:** "Nobody matched that audience — nothing was sent."
  renders through `tone="success"` (`broadcast-panel.tsx:85-88,104`).
- **Adjacent buttons, different hovers:** `regions-panel.tsx:64` `hover:border-slate`
  sits directly beside `:77` `hover:border-signal`.
- **`animate-pulse` means two things:** "polling is live" on Orders (`ui.tsx:260`),
  "a boolean is true" on Launch pay (`settings-panel.tsx:120`).
- **The preview over-promises:** it renders title and body untruncated; a real Android
  notification collapses to roughly one line plus two.
- **No way to stage a closed region:** `regions-panel.tsx:361` hardcodes
  `is_active: true` on create — a new region goes live the moment it's saved.
- **Empty state has no action:** `regions-panel.tsx:101-105` says to add the first
  region; the button is up in the panel header.
- **`NewRegionForm` has no Cancel inside the form** while `RegionRow`'s edit panel
  does (`:308`) — two shapes for one interaction in one file.
- **Two heading scales:** `ui.tsx:335` renders `<h2>` at `text-body`/16px;
  `overview-panel.tsx:106` uses `text-h3`.
- **Four names for hourly pay:** tab "Launch pay" (`console.tsx:157`), panel "Launch
  hourly pay" (`settings-panel.tsx:106`), toggle "Pay riders by the hour" (`:132`),
  stat "Hourly pay" (`overview-panel.tsx:92`).
- **Nothing in the tab bar signals hourly pay is live** — the `Tabs` badge API is
  numeric-only, so the one piece of state that costs money continuously has no
  presence in navigation.
- **`audience.toLowerCase()`** (`broadcast-panel.tsx:190`) produces "Send to accra
  central" for region targets.

## Questions to Consider

**1. Is Broadcast a tab, or a button on an "Announcements" tab whose default state is
the log?** All three of these are pure write surfaces with no read surface. Broadcast
has no history — so when a send times out on 3G, nothing in this interface can tell
the operator whether it landed, and the safest move (do nothing) is the one the UI
makes hardest. Flip it: the tab opens on the last twenty broadcasts with counts,
timestamps and targets; "New broadcast" is a button. The composer gets smaller, the
tool gets trustworthy, and the duplicate-send problem solves itself.

**2. With no audit log and one shared key, is the right next move a confirm dialog or
a name field on the key gate?** A confirm protects against the slip. It does nothing
about nobody ever being able to answer "who turned hourly pay off on Tuesday?" What if
unlocking asked "Who's using this?", stamped every mutation, and showed it in a
broadcast log and a settings-change history?

**3. Hourly pay is described as a launch-period incentive. Why is it a switch and not a
window?** A switch requires a human to remember to turn it off, with no reminder, no
elapsed time, no running cost. Start and end dates turn "we're still paying hourly and
nobody noticed" into something the system knows and can surface.

**4. What changes if the Launch pay tab leads with the bill instead of the switch?**
The screen's headline is currently a boolean; the operator's actual question is "what
is this costing us?" — and the console already computes `hourly_earned` per driver.
Lead with "GHS 4,120 in wages over 7 days across 34 riders at GHS 12.00/hour" and the
switch becomes a footnote to a number that justifies it. The OFF transition gets its
missing reassurance for free.

**5. Why is a region cap a raw integer at all?** The operator's real intent is "open
this area", "stop new riders here", or "we can take about N more". The field asks for
an absolute cap, shows a fill bar computed from a different number, and misreports the
fallback. If the control were "room for N more riders", the nulls, the platform-default
indirection, and the placeholder bug all disappear.
