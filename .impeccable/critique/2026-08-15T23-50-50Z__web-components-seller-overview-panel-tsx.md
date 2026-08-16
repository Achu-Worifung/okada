---
target: the seller overview page
total_score: 22
p0_count: 0
p1_count: 4
timestamp: 2026-08-15T23-50-50Z
slug: web-components-seller-overview-panel-tsx
---
⚠️ DEGRADED: single-context (harness policy forbids spawning sub-agents unless the user asks; Assessment A and B run inline, B after A)

**Target**: `web/components/seller/overview-panel.tsx` → `components/seller/charts.tsx`, on `components/developers/ui.tsx` and `components/app-shell.tsx`, mounted by `components/seller/console.tsx` at `/seller#overview`
**Evidence**: source read in full (panel, charts, console, `use-orders`, `backend/app/modules/sellers/stats.py`, `app/globals.css`); live inspection at `localhost:3000/seller` against the running API (`:8000`) with a real signed-in store, in two states — brand-new (zero orders) and populated (141 orders, 5 live, 4 low-stock rows, a 48-character item name); computed-style and layout sweep in-page; viewport probe at 360/390/430/600/768/900/1024; `detect.mjs` CLI scan plus the in-page detector overlay.

#### Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 2 | Stats are fetched once at mount and never again, while the orders below them poll every 30s — half the screen ages silently, with no "as of" and no refresh |
| 2 | Match System / Real World | 3 | Genuinely good vocabulary ("Takings", "Finding rider", "Running out"), but "On sale" reads as *discounted*, and "▲ 823.9% vs last month" is presented as a fact |
| 3 | User Control and Freedom | 2 | No refresh, no date range, no drill-down; every row is a dead end and "Edit stock" / "See all" drop you into another tab with no target |
| 4 | Consistency and Standards | 3 | Strong shared vocabulary (Panel / StatTile / Notice / QuietButton); broken by an undefined `text-title` token, a hardcoded `#a3211e`, and Signal Green painting the "Cancelled" bar |
| 5 | Error Prevention | 3 | Little destructive surface; the risk is misreading — the current (partial) month is plotted as if complete, and % change is unclamped |
| 6 | Recognition Rather Than Recall | 2 | "Latest orders" carries no time; the threshold behind "Running out" is never named; chart values exist only on hover |
| 7 | Flexibility and Efficiency | 1 | One rigid view: no range control, no export, no drill-down, and every chart hit target is `tabIndex={-1}` so no figure is reachable from a keyboard |
| 8 | Aesthetic and Minimalist Design | 2 | The largest type on the page says "Good afternoon" (26px) while the four headline numbers render at 16px; "Order mix" is a near-dead panel; "Latest orders" repeats the notice at the top |
| 9 | Error Recovery | 2 | A stats failure blanks the entire screen including the orders that loaded fine; "Try again" gives no feedback; the trailing error Notice is unreachable |
| 10 | Help and Documentation | 2 | One excellent inline explanation (what "Takings" excludes) and nothing else; the new-seller state teaches nothing |
| **Total** | | **22/40** | **Acceptable — significant improvements needed** |

#### Anti-Patterns Verdict

**LLM assessment**: This does not look machine-generated in its *writing* — the copy is the best thing on the screen, and the panel's own comments show real thinking ("the delivery fare is the rider's and ours, so it isn't counted here"; a bar list instead of a pie because seven hues can't stay colour-blind-distinct on a phone). Those are decisions, not defaults.

It does look machine-generated in its *composition*. The layout is the canonical admin-dashboard template: four KPI tiles with a corner icon and an uppercase tracked micro-label, a 2:1 area chart beside a bar list, a 2:1 column chart beside a bar list, then a table-ish list. Swap the words and this is any SaaS dashboard from the last five years. Nothing on it says *okada*, *delivery*, or *Accra*. PRODUCT.md's first two design principles are "speed you can feel" and "live status is the hero" — this screen has no motion at all (one `transition-colors` on chart bars), no sense that anything is happening right now, and its treatment of five orders currently moving across the city is a static list with no clock on it. The brand's own promise is missing from the brand's flagship screen.

No banned pattern is present: no gradient text, no glassmorphism, no side-stripe borders, no nested cards, no eyebrow-per-section. The uppercase micro-labels are on stat tiles, which is product-register convention, not the landing-page eyebrow trope.

**Deterministic scan**: `detect.mjs` over `overview-panel.tsx` + `charts.tsx` returned `[]` — clean, exit 0. The source-level rules have nothing to say about a React tree, so this is a weak all-clear rather than a strong one.

The in-page detector, injected into the live rendered dashboard, found 3:
- `text-overflow` — `span.min-w-0.truncate.text-small.font-semibold.text-ink` overflows its box by **237px**. This independently corroborates the responsive break in Priority 1; the detector caught the same defect I measured, from the other end.
- `line-length` — the takings footnote (`p.mt-3.text-micro.text-muted`) runs ~98 chars/line at desktop width, against a 65–75ch target. Real, minor.
- `single-font` — only Hanken Grotesk in use. **False positive here**: product register explicitly permits one well-tuned family, and DESIGN.md forbids a second.

**Visual overlays**: injection succeeded (preflight title set, script tag accepted, detector executed in-page and reported to the console). The tab has since been closed and the live server stopped, so there is no overlay left on screen for you to look at — the console findings above are the full result.

#### Overall Impression

The thinking behind this screen is better than the screen. Someone worked out what a shop owner actually arrives asking, decided the queue and the low-stock list are the two things that need a decision, and wrote honest, plain copy about what the numbers mean. Then the visual layer undid a lot of it: the most important numbers are set at body size, the most important list has no clock on it, and on a phone — the device this audience uses — the page slides sideways.

The single biggest opportunity: **decide that this screen is about *what needs doing right now*, and let the historical figures be second.** Today's takings, the live queue with ages, and what's running out belong at the top at full weight; twelve months of takings and an all-time status mix are reference material, not the lede. Right now they occupy the same visual tier, and the reference material is winning.

#### What's Working

- **The copy, and the honesty of the numbers.** "What the shop itself earned — the delivery fare on each order is the rider's and ours, so it isn't counted here" is better than most fintech dashboards manage. Cancelled orders counted as orders but not as revenue; a change % that returns `null` in the first month instead of inventing "+100%"; comparing the same *slice* of last month rather than 3 days against 31 — these are the decisions that make a figure trustworthy, and they were all made correctly in `stats.py`.
- **The charts are the right charts, hand-built for the right reasons.** One series, one hue, no library on a metered connection; a labelled bar list instead of a pie because seven statuses can't stay distinguishable for a colour-blind reader in sunlight; labels as HTML outside the stretched SVG so they don't smear. The reasoning holds up.
- **The low-stock row writes the state, not just the colour.** "Sold out" in words next to red, "2 left" in ink — the correct move, and consistent with the accessibility rules in PRODUCT.md.

#### Priority Issues

**[P1] The dashboard scrolls sideways on every phone width**

Measured in-page: at 390px the document is **557px wide** — 167px of horizontal overflow. At 360px it's 196px; at 430px, 128px. It disappears at 600px, so this is phones only, which is the entire primary audience. Panning right clips the header, the greeting and the "Today" tile out of view.

The driver is `min-width: auto` on grid items. The two `<div className="grid gap-4 lg:grid-cols-3">` rows collapse to one column on mobile, and the "Best sellers" panel's min-content is 533px — a long item name ("Grilled tilapia with banku and shito on the side") inside `min-w-0 truncate` still contributes its nowrap width to the grid track. The track expands, and the sibling "Orders" panel is dragged out with it.

- **Why it matters**: a seller on a phone gets a dashboard that won't sit still under their thumb, with content hidden off the right edge and no indication it's there. It only triggers when an item name is long, so it will pass every test with short seed data and fail in the real world, where "Grilled tilapia with banku and shito" is an ordinary menu line.
- **Fix**: add `min-w-0` to the `<Panel>` sections that sit in a grid (or make the grid `grid-cols-[minmax(0,1fr)] lg:grid-cols-3`). Then re-probe: `documentElement.scrollWidth` must equal `innerWidth` at 360/390/430. Give `BarList`'s label span an explicit `min-w-0` on the flex row too, not only on the span.
- **Suggested command**: `/impeccable adapt`

**[P1] `text-title` is not a token, so the four headline numbers render at body size**

`StatTile` sets `text-title` on the value. There is no `--text-title` in `app/globals.css` and no `.text-title` rule in any stylesheet — verified in the live page. Computed font-size of "GH₵ 672.00" is **16px**, identical to body copy; the only thing separating it from a paragraph is `font-weight: 800`. Meanwhile `h2` — the greeting — computes to **26px**.

- **Why it matters**: the largest, most prominent text on the seller's dashboard is the word "afternoon", and the numbers they came for are the same size as the sentence next to them. This is a hierarchy inversion, and it's silent: nothing errors, the class is simply inert, so it survives review.
- **Fix**: either add a `--text-title` step to the token scale (≈1.75rem/28px, fixed rem — product register, not fluid) or set the tile value to an existing step. Then take the greeting down: the seller's own store name and the live state deserve the top slot more than "Good afternoon" does. While you're in there, `truncate` on a money value silently amputates digits — a six-figure month would render "GH₵ 1,23…". Wrap or shrink, never truncate money.
- **Suggested command**: `/impeccable typeset`

**[P1] "Latest orders" has no clock, so the one urgent thing on the page is invisible**

Each row is *name · status chip · amount*. In the live dashboard the five rows read New / Accepted / Preparing / Finding rider / Out for delivery — and all five wear the same green "live" chip. Nothing says that "Finding rider" has been sitting for 3 hours and "New" arrived 4 minutes ago. Rows aren't clickable either; the only way in is "See all", which lands on the queue with no idea which order you wanted.

- **Why it matters**: this panel exists to answer "what needs me right now", and it answers "five things, all equally green". Age is the whole signal in a queue worked in minutes — PRODUCT.md's own framing. `ui.tsx` already exports the relative-time helper this needs, built for exactly this reason.
- **Fix**: add the relative age to every row (`<time dateTime>` with an exact `title`), sort or flag by age, and make the row itself a link into the order. Then reconsider whether this panel and the "N orders are waiting on you" notice should both exist — with ages present, the list *is* the notice, and the notice is redundant.
- **Suggested command**: `/impeccable clarify`

**[P1] The figures freeze at mount while the orders under them keep polling**

`OverviewPanel` calls `sellerApi.stats(token)` in one `useEffect` and never again. `useOrders` polls every 30s on this tab. So after an hour with the dashboard open, "Latest orders" is current, "Today GH₵ 672.00" is an hour old, and there is nothing on screen that distinguishes them. There is no refresh control, no "as of" stamp, and no reaction to the tab becoming visible again.

- **Why it matters**: a stale number that looks live is worse than a missing one. A seller checks today's takings mid-afternoon, sees the same figure they saw at 11am, and either mistrusts the dashboard or misreads their day.
- **Fix**: refetch stats on the same visibility/interval schedule `useOrders` already implements (the hook is the model — reuse its pattern rather than inventing a second one), and stamp the header with "as of 14:32" plus a manual refresh. Related: the "Try again" button on a failed load sets no busy state, so a slow retry looks like a dead button — `QuietButton` already takes `busy`.
- **Suggested command**: `/impeccable harden`

**[P2] The new seller's first screen is a wall of zeros**

Verified live on a fresh account: four tiles reading GH₵ 0.00 / GH₵ 0.00 / 0 / 0, an area chart flatlined on its own axis, a column chart of fourteen 2px stubs, "No orders yet.", "Nothing sold yet.", "Nothing yet." — and one honest line of copy that this fills in later. What the seller must actually do next (add items, finish the store profile, confirm their email so the store can open) appears nowhere on this screen except the shell's verification banner.

Two smaller cuts in the same state: the empty charts announce themselves to screen readers as "12 points, highest GH₵ 1.00" and "14 days, busiest 1", because `Math.max(...values, 1)` treats the floor as data — a figure that doesn't exist, read aloud as fact. And "ON SALE 0" is the tile that would matter most to a new seller, sitting fourth and silent.

- **Why it matters**: this is the first screen after signup, and it currently reports failure at a moment when nothing has failed. PRODUCT.md asks empty states to teach the interface.
- **Fix**: branch the whole panel on `stats.orders.total === 0`. Replace the charts with a short setup path — add your first item → set your hours → confirm your email → open the store — driven by the data already on hand (`catalog.items`, `store.is_open`, `seller.email_verified`). Keep the tiles only once there is something in them. Fix the aria labels to say "no data yet" when the series is empty.
- **Suggested command**: `/impeccable onboard`

#### Persona Red Flags

**Sam (screen reader / keyboard)**: Cannot read a single figure out of any chart. All 26 hit targets carry `tabIndex={-1}` — verified in the live accessibility tree — so tab order skips every one, while the code comment above them claims "Focusable too, so the same numbers are reachable from a keyboard." The comment and the code disagree, and the code wins. The only alternative text is `role="img"` with a one-line summary ("12 points, highest GH₵ 14,208"), so eleven of twelve months are simply unavailable. On load, the skeleton's `<p className="sr-only" role="status">Loading your figures…</p>` sits *inside* a container with `aria-hidden="true"`, which hides it — the one loading announcement on the screen never reaches a reader. Tooltips are hover-only, so touch and keyboard both miss them.

**Auntie Efua (market seller, Android phone, metered data — the PRODUCT.md primary user)**: Opens the dashboard between customers and the page slides sideways under her thumb (167px at 390px). The takings figure she came for is the same size as the sentence above it. Five orders are live and she cannot tell which one has been waiting three hours. She scrolls past twelve months of history and an all-time status mix to reach "Running out", which tells her the tilapia is at 3 without telling her what her threshold is or letting her fix it from there — "Edit stock" drops her in the catalog with no item selected, so she has to remember which four items she just read.

**Alex (power user)**: One fixed view — no date range, no comparison period, no export, no drill-down from any number to the rows behind it. Cannot refresh without a full page reload. Reads "▲ 823.9% vs last month" and immediately distrusts the whole screen, because no unclamped ratio is a real business fact. The "Order mix — All time" panel is the same six rows every day forever; it takes a third of a screen row and tells him nothing he didn't know yesterday.

#### Minor Observations

- **Signal Green is painting "Cancelled".** In "Order mix", every bar is `bg-signal` — the colour DESIGN.md reserves for go / active / live. A cancellation rate drawn in the go colour is semantically backwards. Neutral (`slate`) for terminal-negative, green only for the live states, and consider showing cancel *rate* rather than a raw count.
- **The current month is plotted as a complete one.** The last point of "Takings — last 12 months" is always a partial month, so the trend always ends in an artificial cliff (or, mid-seed, an artificial spike). Dash the final segment, or label it "so far".
- **`change` has no floor and no ceiling.** `823.9%` will be the normal case in month two. Clamp the display, or switch to an absolute delta ("GH₵ 4,300 more than this time last month") which can't go absurd.
- **`rising = (change ?? 0) >= 0`** paints an exact 0.0% change green with an ▲. Flat is not up.
- **"On sale" means "listed", not "discounted"** — the one place the plain-language voice slips. "In your catalog" or just "Items".
- **The hidden-items count is suppressed whenever variants exist.** `hint` falls back to `hidden` only when `variants === 0`, so a store with options and a hidden item never learns about the hidden item from this screen.
- **`{error && <Notice tone="error">}` at the end of the panel is unreachable.** `error` can only be set on a load that also leaves `stats` null, which returns early above it. Dead code that reads like a safety net.
- **`#a3211e` is hardcoded in three files** (here, `ui.tsx`, `page.tsx`) because the `--color-danger` token (`#d03430`) doesn't clear AA as small text. That's a missing token, not a per-file decision — add `--color-danger-ink` and stop repeating the hex.
- **Panel headings concatenate in the accessibility tree**: "TakingsLast 12 months", "Best sellersBy takings" — the note is a sibling span with a margin but no space. Add a space or move the note out of the `<h3>`.
- **Side panels stretch to their tall neighbours**, leaving a large void under "Best sellers" and "Order mix" at desktop width. `items-start` on the grid, or let the short panel be short.
- **No motion anywhere**, and PRODUCT.md's first principle is "speed you can feel". The skeleton is four static grey rectangles — no pulse, so a slow connection reads as an empty dashboard rather than a loading one. A count-up on the tiles and a stagger on the queue rows (both with a reduced-motion path) would cost nothing and would put the brand back on the screen.
- **The skeleton's shape doesn't match the page** — it draws the header, tiles and one chart row, then the real content lands two rows taller, so the page jumps at the end of the load it was supposed to stabilise.

#### Questions to Consider

- If this screen could show only three things, which three? Everything else is competing with them right now, at the same weight.
- The queue notice, the "Latest orders" panel and the Orders tab badge are three renderings of one fact. What if there were one, and it were the biggest thing on the page?
- "Live status is the hero" is the product's own second principle. What would this screen look like if the five moving orders were the hero, and the twelve-month chart were a link?
- What does a seller do with "Order mix — all time"? If the answer is "nothing", what belongs in that space — today's hours, the cancellation rate, repeat customers?
- Who is this screen for at 07:00, before the shop opens? Right now it shows yesterday's history and an empty queue. Is there a version that helps them start the day?
