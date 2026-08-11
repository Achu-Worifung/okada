---
target: the /seller route
total_score: 18
p0_count: 1
p1_count: 4
timestamp: 2026-08-11T02-52-35Z
slug: web-app-seller-page-tsx
---
⚠️ DEGRADED: single-context (harness policy forbids spawning sub-agents unless the user asks; Assessment A and B run inline, B after A)

**Target**: `web/app/seller/page.tsx` → `components/seller/{console,auth-panel,orders-panel,items-panel,store-panel}.tsx`, on `components/developers/{console-shell,ui}.tsx`
**Evidence**: source read in full; live inspection at `localhost:3000/seller` against the running backend (`:8000`) with a real signed-in store; catalog populated with three edge-case items via the API and removed afterwards; computed-contrast sweep and accessibility-tree read in-page; `detect.mjs` CLI scan.

#### Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 2 | Polling dies with the tab; `Refresh` gives no feedback; no "as of" time; every button in a card shares one `busy` so "Working…" lands on the wrong one |
| 2 | Match System / Real World | 2 | "DEVELOPER ACCOUNT", "Latitude/Longitude", `paystack · pending`, "Check that the backend is running", "Talking to …/api/v1" — shown to a market seller |
| 3 | User Control and Freedom | 2 | Deleting a GH₵0 item asks for confirmation; cancelling a customer's paid order does not |
| 4 | Consistency and Standards | 2 | Description is a textarea in Store and a single-line input in Catalog; confirm-before-destroy applied to the lesser action only |
| 5 | Error Prevention | 1 | Free-text lat/lng with no range check — `55.56` instead of `5.556` silently dispatches riders to Poland; price 0 accepted |
| 6 | Recognition Rather Than Recall | 2 | Coordinates must be fetched from another app and carried back; recipient phone is fetched and never shown |
| 7 | Flexibility and Efficiency | 1 | No tab keyboard nav, no bulk actions, no search/sort, no status filter (the API supports one), no deep links, unbounded order history |
| 8 | Aesthetic and Minimalist Design | 3 | Genuinely restrained and on-system; loses points for the API-URL footer, the wrong eyebrow, and three equal-weight buttons per catalog row |
| 9 | Error Recovery | 2 | A network blip during session restore drops a signed-in seller onto the sign-**up** form |
| 10 | Help and Documentation | 1 | The only help affordance is a button to *developer* documentation. No password reset, no support, no payout explanation |
| **Total** | | **18/40** | **Poor — the visual system is ahead of the task design by a wide margin** |

The number is harsher than the page looks, and that gap is the finding. Craft (typography, restraint, token discipline) scores like a 30. Task design — what a seller in Accra actually has to do to take an order — scores like a 12.

#### Anti-Patterns Verdict

**Does this look AI-generated? No.** This is one of the cleaner surfaces I've reviewed. No gradient text, no glassmorphism, no side-stripe borders, no hero-metric template, no identical card grid, no second font, no second shadow. Radii, spacing and colour all resolve to DESIGN.md tokens. The one shared-ban brush is the tiny uppercase tracked eyebrow — but it appears once, as console-shell system voice rather than section scaffolding, so it isn't the AI grammar tell. Its problem is that it says the wrong words (below).

The product-register slop test — *would someone fluent in Linear/Stripe trust this?* — fails on a different axis. There's no strangeness-without-purpose; there's **category infidelity**. This is the developer console with the nouns swapped, and the seams are visible in the shell, the copy, and the information a seller is given to act on.

**Deterministic scan**: `detect.mjs` returned **0 findings** across `web/app/seller`, `web/components/seller`, and `components/developers/ui.tsx` (exit 0). The same detector returns 30+ advisory findings elsewhere in `web/` (off-ramp font sizes in `components/admin/console.tsx:282`, `components/docs/*`, an undocumented rgba in `sections/download-cta.tsx:15`), so it is working — the seller route is genuinely clean of stylistic drift. A computed-contrast sweep of every text node in `<main>` against its resolved background found **zero** AA failures at either size threshold. Nothing the detector could see is wrong here; everything wrong is semantic.

**Visual overlays**: none. I did not run the `detect.js` in-page overlay, because the CLI scan of this target found nothing to overlay. Browser evidence came instead from live screenshots at three tab states plus the signed-out state, an accessibility-tree read, and a scripted contrast audit. Treat "no overlay" as "nothing to highlight", not as a skipped step. (One console error appeared and is *not* a defect: a hydration attribute mismatch caused by the Grammarly extension injecting `data-gr-ext-installed` on `<body>`.)

#### Overall Impression

Someone built this with taste and restraint, then shipped it before asking what a seller's day looks like. The tokens, the flat hairline system, the one green — all held. What's missing is the shape of the job: a kitchen in Osu with three orders on the counter, a phone in one hand, and a customer who wants to know where their food is.

The single biggest opportunity: **the Orders tab should be the product, and right now it's a list**. It has no clock, no phone number, no notification, and it stops updating the moment the seller touches the Catalog tab. Everything else on this page is setup; that tab is the business.

#### What's Working

- **Token discipline is real, not decorative.** Zero literal colours, zero off-ramp type sizes, zero contrast failures across the whole route, verified by two independent passes. The `Field`/`Button`/`Notice`/`StatusChip` vocabulary is used consistently, and the focus treatment in `ui.tsx:48` — border shift for the mouse, ring for `focus-visible` — is a deliberate, correct distinction most teams never make.
- **The state machine is modelled honestly.** `OrderActions` (`orders-panel.tsx:234`) renders exactly the transitions available at each status, and nothing else. No disabled-button soup, no "advance order" dropdown. "Mark ready — find a rider" is the best line of copy on the page: it names the action and the consequence in five words.
- **The empty states teach.** "When a customer places an order it appears here. Accept it, prepare it, then mark it ready — we find a rider and handle delivery." That's the whole product model in one sentence, at the exact moment a new seller needs it.

#### Priority Issues

**[P0] You cannot open your store without typing GPS coordinates**

`store-panel.tsx:132-135` gates the entire product behind two free-text fields labelled "Latitude" and "Longitude". `is_deliverable` is false until they're set, `Open for orders` stays disabled, and no orders can arrive. There is no map picker, no address geocoding, no "use my current location", no help text explaining where a number like `5.5560` comes from. The audience in PRODUCT.md is "everyday people in Accra" on a phone — this asks them to leave the product, find a coordinate lookup, and carry two decimals back. Worse, nothing validates them: `Number.isNaN` is the only check, so a seller who types `55.560` instead of `5.5560` gets a saved, "deliverable" store whose pickup point is in the Baltic, and every rider dispatch after that is wrong with no error anywhere.

*Why it matters*: this is the activation gate. Every seller who can't clear it never becomes a seller, and every seller who clears it wrongly becomes a support ticket and a failed delivery.

*Fix*: replace the two fields with a location step — address input with geocode-and-confirm on a small map, plus "use my current location", writing lat/lng behind the scenes. If a picker is out of scope this sprint, at minimum: `inputMode="decimal"`, a bounds check against Ghana's envelope (lat 4.5–11.2, lng -3.3–1.2) with a plain-language error, and a hint linking to how to read coordinates off a phone map.

*Suggested command*: `/impeccable shape` (design the pickup-location step), then `/impeccable harden`

---

**[P1] The seller dashboard is wearing the developer portal's clothes**

`ConsoleShell` (`components/developers/console-shell.tsx:35-54`) hardcodes a green key icon captioned **"DEVELOPER ACCOUNT"** and a button labelled **"Documentation"** pointing at `/developers`. `app/seller/page.tsx:16` reuses it verbatim, so the first two things a food vendor reads on their own dashboard — including on the sign-up screen, before they have an account — are that this is a developer account and that they should go read the API docs. `console.tsx:196` closes the page with `Talking to http://localhost:8000/api/v1`. The route isn't in the site nav either (`content/site.ts` lists Track and Developers, no Sell), so there is no way to reach `/seller` except by knowing the URL.

*Why it matters*: PRODUCT.md's third design principle is "trust through clarity", on the premise that handing a stranger your goods is the core anxiety. A seller who lands on a page telling them they're a developer has been told, in the first second, that this product wasn't built for them.

*Fix*: parameterise `ConsoleShell` — take `eyebrow` (`{icon, label}`) and `back` (`{href, label}`) as props; developer dashboard passes "Developer account" / "Documentation", seller passes "Your store" / a seller help link. Drop the API-URL footer from the seller console entirely (it's a developer-portal debugging affordance). Add "Sell with us" or similar to `nav` in `content/site.ts`.

*Suggested command*: `/impeccable clarify`

---

**[P1] The order queue is neither live nor actionable**

Five defects in one panel, all pointing the same way:

1. **Off-tab blindness.** `console.tsx:177` conditionally mounts `<OrdersPanel>`, so switching to Catalog or Store unmounts it and kills the 8-second poll (`orders-panel.tsx:64-68`). While a seller edits a price, no new order can reach them. There is no count badge on the Orders tab, no title flash, no sound.
2. **The mirror image.** When it *is* mounted it polls every 8s forever with no `document.hidden` check — a background tab left open all day is a request every 8 seconds on the "intermittent and expensive mobile data" PRODUCT.md names as a hard constraint.
3. **No clock.** `formatDate` (`ui.tsx:237`) renders day/month/year only. Every order placed today shows the identical string "10 Aug 2026". In a queue where the seller must act within minutes, the time field carries zero information.
4. **No phone.** `recipient_phone` is fetched, typed, and never rendered. When a customer's note is ambiguous or the address is wrong, the seller's only recourse — call them — isn't on the card.
5. **Unguarded cancel.** `Cancel` (`orders-panel.tsx:243`) fires immediately, cancelling a customer's order irreversibly. Meanwhile deleting a catalog item requires an inline "Yes, delete" confirmation (`items-panel.tsx:262`). The confirmation is on the lesser action.

Plus: `payment_method` and `payment_status` print raw enum values (`paystack · pending`); delivered and cancelled orders are pooled under a heading that says "Completed"; and every order the store has ever taken renders as a full card, polled forever, with no pagination or status filter — though `sellerApi.listOrders` already accepts one.

*Why it matters*: "Live status is the hero" is design principle #2. This panel is where that principle is either earned or abandoned, and right now the seller's awareness of their own business is a function of which tab they left open.

*Fix*: lift the orders poll into `SellerConsole` so it runs regardless of tab, badge the Orders tab with the active count, and pause on `document.hidden`. Show relative time ("4 min ago", `title` on hover for the absolute) — that's the field sellers actually read. Render the phone as a `tel:` link. Add an inline confirm to Cancel matching the item-delete pattern, and say what it does ("Cancel this order? The customer is notified and refunded."). Map payment enums to sentences. Split "Delivered" from "Cancelled". Cap the history list and filter server-side.

*Suggested command*: `/impeccable harden`, then `/impeccable clarify` for the copy

---

**[P1] ARIA that announces a contract it doesn't honour**

Verified in the live accessibility tree, not inferred:

- **The tabs aren't tabs.** Both tablists (`console.tsx:155-174`, `auth-panel.tsx:55-79`) set `role="tablist"` and `role="tab"` with `aria-selected`, but there are **zero** `role="tabpanel"` elements on the page, no `aria-controls` on any tab, and no `tabindex` management or arrow-key handler. A screen reader announces "tab, 1 of 3", the user presses → as the pattern promises, and nothing happens. Half-implemented ARIA is worse than plain buttons, which would have worked.
- **An orphaned label.** `store-panel.tsx:112-122` writes `<label>Description</label>` with no `htmlFor` over a `<textarea>` with no `id` and no `aria-label`. Confirmed unlabelled in the tree. Every other field on the route uses `Field`'s `useId()` pairing correctly — this one hand-rolled control is the exception, and it's also the reason Store gets a textarea while Catalog's identically-capped 2000-character description gets a single-line input.
- **Shared busy state.** `OrderCard` (`orders-panel.tsx:162`) holds one `busy` for the whole card, and `Button` swaps its children for the literal string "Working…" (`ui.tsx:141`). Press "Accept order" and the adjacent "Cancel" also relabels itself "Working…" — a destructive button whose text changes under the user's focus, announcing the wrong operation. Same pattern in `ItemRow` (Hide/Edit/Delete) and `StorePanel` (Save/Open for orders).

*Why it matters*: PRODUCT.md commits to WCAG 2.1 AA. The colour half of that commitment is met everywhere on this route — verified, zero failures. The semantics half is where it breaks, and semantics are what a screen-reader user has instead of the visual system that's working so well.

*Fix*: either add `role="tabpanel"` + `aria-controls`/`aria-labelledby` + roving tabindex + arrow keys, or drop the tab roles and ship a plain button group (honest and cheaper). Extract a `TextArea` primitive alongside `Field` with the same `useId()` pairing and use it in both panels. Make `busy` per-action, not per-card, and render the spinner beside the label rather than replacing it.

*Suggested command*: `/impeccable audit`

---

**[P1] Locked out with no way back in**

`auth-panel.tsx` has no "Forgot password?" link, no password-reveal toggle, and no support contact. A seller who forgets a 10-character password has no recovery path anywhere in the product. Related failure modes in the same area: the sign-in default is **Create store**, so an expired session lands a returning seller on the sign-up form; and in `console.tsx:73-80`, any non-401 failure during session restore (a dropped connection — the expected case for this audience) leaves `token` unset and renders that same sign-up panel, so an offline seller is shown a "create an account" screen with a red error above it. The error copy they get is `apiRequest`'s network message: *"Could not reach the API at http://localhost:8000/api/v1. Check that the backend is running."*

*Why it matters*: this is a livelihood tool. Losing access to it means losing a day's orders, and the product currently offers no answer beyond a link to developer documentation.

*Fix*: ship password reset (or, if the backend doesn't have it, a support route and an honest line saying so). Default the panel to Sign in when a token was present but failed. Distinguish "your session expired, sign in again" from "we can't reach OkadaDrop right now — check your connection and retry" and give the latter a Retry button rather than a sign-up form. Never surface `API_BASE_URL` in user-facing copy.

*Suggested command*: `/impeccable harden`, then `/impeccable clarify`

#### Persona Red Flags

**Ama (project-specific — Accra kitchen owner, phone-only, mixed literacy, expensive data)**
Derived from PRODUCT.md's audience and brand personality. Ama runs a waakye spot in Osu.
- Stops dead at "Latitude". She has never typed a coordinate and there is nothing on the page that tells her how. Her store never opens. **This is the whole funnel.**
- Told she has a "Developer account" on her own dashboard, and offered "Documentation" as the only help.
- Sets a price with a keyboard full of letters — `price`, `lat` and `lng` are all `type="text"` with no `inputMode`, so the numeric keypad never appears.
- Switches to Catalog to fix a price, and stops receiving orders until she switches back. Nothing tells her this.
- Reads "paystack · pending" and doesn't know whether she's been paid. Nothing on this page explains payouts at all.
- Forgets her password after a week. There is no way back into her business.

**Alex (power user)**
- Can't arrow between the three tabs despite them announcing as tabs; can't deep-link to `/seller?tab=catalog`; browser Back exits the dashboard instead of returning to the previous tab.
- No bulk operations on the catalog — hiding twelve items for a slow day is twelve round-trips, each re-fetching the entire list (`onChanged` → `refreshItems`).
- No status filter on orders even though `listOrders` takes one; no search; no sort. A 200-order store renders 200 full cards on every load.
- Presses Accept, watches both buttons say "Working…", can't tell which one he pressed.

**Sam (screen reader + keyboard)**
- Announced "tab, 3 of 3" and pressing arrow keys does nothing — no tabpanel exists to move to (confirmed: zero `role="tabpanel"` in the DOM).
- Reaches the Store description and hears an unlabelled text area.
- Focus indicators are correct throughout (`focus-visible` ring, verified) and contrast passes everywhere — genuinely good, and it makes the semantic gaps more frustrating, not less.
- Polling replaces the order list every 8 seconds with no `aria-live` region and no focus management; a new order arriving mid-read silently changes what's under the cursor.

#### Minor Observations

- **[P2] The catalog row buries the number sellers scan for.** Price renders at 13px muted, mid-sentence, concatenated with the description: `GH₵ 35.00 · Large portion with chicken` (`items-panel.tsx:250-253`). It should be the second-loudest thing in the row after the name.
- **[P2] Long descriptions break the row's scan path.** No line clamp, so a paragraph-length description reflows the row and pushes the action group from right-aligned to left-aligned. Observed live: Delete sat at x≈1145 on one row and x≈536 on the next. A destructive control that moves between rows is a misclick generator.
- **[P2] Three equal-weight buttons per row.** Hide / Edit / Delete are all 48px, all the same shape. Twenty items is sixty buttons with no hierarchy. Product register: one primary, one or two secondary, rest in a menu.
- **[P2] `GH₵ 0.00` saves without a word.** `priceNum >= 0` accepts zero; a mistyped price ships a free item to the shop.
- **[P2] The store's setup notice is styled as an alarm.** `Notice` only has `error` and `success` tones, so "add your pickup location" — a first-run instruction, not a failure — renders as a red `role="alert"`. A brand-new seller's first view of the Store tab is an error message. Add an `info` tone.
- **[P2] "Open for orders" is weaker than "Save changes".** The page's actual goal is a pale secondary button beside a green primary that only persists a form. Invert them once the store is deliverable.
- **[P2] Cancelled orders are filed under "Completed"** (`orders-panel.tsx:129`).
- **[P2] The signed-out page sells nothing.** A 3-field form in a large white void. No commission, no payout timing, no proof, no answer to "why would I put my business on this."
- **[P3] Tab state isn't in the URL**, so refresh always returns to Orders and nothing is linkable.
- **[P3] Scroll position survives tab switches**, so switching from a long catalog to Store drops you mid-form.
- **[P3] "Loading your store…" is a centred line of text.** Product register asks for skeletons; this is one step below a spinner.
- Not a defect, recorded for completeness: the Next.js dev overlay's "1 Issue" is a Grammarly extension hydration mismatch on `<body>`, not application code.

#### Questions to Consider

- What if the Orders tab weren't a tab? It's the only surface a seller looks at during service; Catalog and Store are setup they touch weekly. What would this page look like if orders were the page, and setup lived behind a settings link?
- Does a seller ever need to know their store's latitude? If the answer is no — and it is — why is it a field?
- When a rider is on the way to collect, what does the seller see? Right now: the sentence "Ready — finding a rider to collect it." The customer app gets a live map. Which of those two people is holding the food?
- What does this page owe a seller about money? Right now it shows a raw payment enum and nothing else. No balance, no payout schedule, no commission. That's the second question every seller asks after "did the order come through."
- If a seller opened this on the same phone they use to take orders — the actual device, one-handed, in a kitchen — what would you delete first?
