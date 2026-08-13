---
target: the store page on mobile
total_score: 20
p0_count: 0
p1_count: 3
timestamp: 2026-08-13T04-08-09Z
slug: e-lib-features-shop-presentation-store-screen-dart
---
⚠️ DEGRADED: single-context (this session's harness policy forbids spawning sub-agents unless the user asks; Assessments A and B were run inline in one context)

**Target:** `mobile/lib/features/shop/presentation/store_screen.dart` (471 lines) — the customer-facing store page on Android.
**Evidence:** six rendered frames (light, cart, scrolled, dark, empty catalog, 320dp @ 200% font) captured by driving the real widget tree through `flutter test --update-goldens` with the bundled Hanken Grotesk loaded. `detect.mjs` was **not** run: it is an HTML/CSS rule engine and this is a Flutter/Android target, per the skill's native-platform rule.

#### Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 2 | Bare `CircularProgressIndicator` for the catalog (`store_screen.dart:34`) where every other shop screen ships a skeleton. Cart bar appears between two frames with no motion. No open/closed, no ETA, no delivery-fee signal. |
| 2 | Match System / Real World | 3 | Copy is plain and correct — "Add", "Sold out", "12 reviews", cedi formatting. The store's own facts (address, category, description) are all parsed and none are shown. |
| 3 | User Control and Freedom | 1 | The header lives **inside** `data:` (`store_screen.dart:42–69`), so the loading and error states render with no back button at all. No pull-to-refresh. The only exit is the system gesture. |
| 4 | Consistency and Standards | 1 | Five shared components bypassed on one screen: `ScreenHeader`, `CartBar`, `SkeletonRows`, `ErrorRetry`, `EmptyState` — plus a hardcoded `22` gutter against the app's `somaGutter`/26. |
| 5 | Error Prevention | 3 | The cross-store cart confirm (`_ItemRow._add`) is genuinely good. Sold-out items can't be added. Review eligibility is now asked before the action is offered. |
| 6 | Recognition Rather Than Recall | 2 | Reviews sit below the entire catalog; the header's "4.3 · 12 reviews" is inert text, not a link to them. Nothing carries over from the store card you tapped. |
| 7 | Flexibility and Efficiency | 2 | No in-catalog search, no sections/categories on a long menu, no reorder. The stepper is efficient. |
| 8 | Aesthetic and Minimalist Design | 3 | The real strength: flat, calm, correct rhythm, and `_ItemRow`'s name → description → price hierarchy reads at a glance. Undercut by a glow-less cart bar and a bare empty state. |
| 9 | Error Recovery | 1 | A failed catalog load is one centred sentence — no retry, no refresh, no back. Leaving and re-entering the screen is the only recovery. |
| 10 | Help and Documentation | 2 | No explanation of delivery cost or timing anywhere before checkout. The new review note is the one piece of inline teaching on the screen. |
| **Total** | | **20/40** | **Acceptable — bottom edge. Significant improvements needed.** |

#### Anti-Patterns Verdict

**LLM assessment: not AI slop.** This screen is unmistakably the product of a real, opinionated system — Signal Green used only for go/active, flat surfaces with hairline borders, one type family carrying hierarchy by weight, no gradient text, no glass, no eyebrow kickers, no identical card grid. It passes the category-reflex test at both altitudes: nothing about it reads "generic delivery app template."

Its failure mode is the *product*-register one instead: **strangeness without purpose, in the form of drift from its own system.** A user fluent in the rest of this app hits a screen where the header, the loading state, the error state, the empty state and the cart bar all behave differently from the six screens around them.

**Deterministic scan:** not applicable (native target; `detect.mjs` reads HTML/CSS).

**Provenance of the drift — this is the headline.** `git diff 4d169ec d525083 -- store_screen.dart` shows the merge in `d525083` ("feat: added seller things") reverted the screen to a pre-fix ancestor. The commit it clobbered, `4d169ec`, was the fix pass for `.impeccable/critique/2026-08-12T04-47-25Z__mobile-lib-features-shop.md`, which had flagged exactly these items ("`store_screen` renders its header *inside* `data:`", "a hand-built green bar standing in for `PrimaryButton`", "`CircularProgressIndicator` where the rest of the app ships `SkeletonCards`"). Every one of those fixes exists in the repo and is no longer wired to this screen. `CartBar` in `cart_bar.dart` currently has **zero callers** — its own doc comment describes the bug it was written to kill, and that bug is live again 100 lines away.

**Visual overlays:** not applicable — no browser surface. Frames were rendered directly from the widget tree instead.

#### Overall Impression

Composed and confident where it's intact; the item list is the best thing here and needs nothing. But the screen has silently reverted to a worse version of itself, and two of the regressions are now provable failures rather than opinions: the cart bar overflows and hides the user's total on a small phone at large type, and the sold-out row's blanket opacity drops its text under WCAG AA. The single biggest opportunity is not new design — it is restoring the version that already existed and adding the two facts a customer actually needs (what delivery will cost, and how the reviews are earned).

#### What's Working

1. **`_ItemRow`'s hierarchy.** Name at 15/600, description at caption, price at `titleM` below it — the price is the second-most-important fact and reads like it. The comment in the code says exactly why it was moved off `labelBold`, and it was right.
2. **The cross-store cart confirmation.** `wouldReplaceCart` → `confirmAction` names the store, counts the items, and offers "Keep my cart". This is error prevention done properly, and it's rare.
3. **Restraint with green.** Signal Green appears on exactly four things: the Add button's border/tint, the selected stepper, the rating star, and the cart bar. Nothing decorative. The One Green Rule holds.

#### Priority Issues

**[P1] The merge reverted five shared components; the screen is running a pre-fix ancestor.**
- *Why it matters:* loading and error states have no back button (`store_screen.dart:33–41`); a failed catalog has no retry and no pull-to-refresh, so a five-second outage becomes "leave the screen"; the empty catalog is one grey sentence in 1,400px of white; the gutter is 22 against the app's 26, so this screen's left edge doesn't line up with the one it was pushed from.
- *Fix:* restore `ScreenHeader` outside the async switch, `SkeletonRows(count: 7, leadingSize: 56)`, `ErrorRetry`, `EmptyState`, `RefreshIndicator`, and `somaGutter(context)` — all still present in the repo at `4d169ec`. Keep the newer additions (reviews, `ShopImage`, banner, rating chip) on top.
- *Suggested command:* `/impeccable polish mobile/lib/features/shop/presentation/store_screen.dart`

**[P1] The private `_CartBar` overflows by 218px at 320dp / 200% font — the total is off-screen.**
- *Why it matters:* reproduced in a rendered frame: the bar reads "2 itemsView ca" with the overflow stripe, and `View cart · GH₵ 90.00` plus the arrow are gone. A user who cannot see what they are about to be charged will not tap. 200% system font on a ~320dp phone is ordinary for this audience, and the app promises to honour it. `_CartBar` also has no Signal Glow, no screen-reader name, no entrance animation, and a fixed `height: 56` (`store_screen.dart:439–470`).
- *Fix:* delete `_CartBar` and mount the shared `CartBar(cart: cart, onTap: …)`, which already solves all five (flex 2:3 with ellipsis, `minHeight`, glow, `Semantics`, `AnimatedSwitcher`). It currently has zero callers.
- *Suggested command:* `/impeccable adapt mobile/lib/features/shop/presentation/store_screen.dart`

**[P1] The sold-out row's blanket `Opacity(0.55)` pushes its text under WCAG AA.**
- *Why it matters:* `_ItemRow` wraps the whole row (`store_screen.dart:167`). On white, `textMuted #6A6F7B` at 55% composites to ~`#ADB0B6` = **2.2:1** (needs 4.5). The item name and price composite to **4.4:1** — also under. So the row a customer most needs to *read* ("is it back yet? what does it cost?") is the least legible thing on screen, in an app whose PRODUCT.md targets outdoor daylight.
- *Fix:* drop the `Opacity` wrapper. Signal unavailability with structure instead: keep the "· Sold out" suffix, swap the Add button for a muted "Sold out" chip, and dim only the thumbnail. Text stays at full ramp colour.
- *Suggested command:* `/impeccable audit mobile/lib/features/shop/presentation/store_screen.dart`

**[P2] Star ratings carry the number in shape alone, and say nothing to a screen reader.**
- *Why it matters:* `_ReviewTile` renders five bare `Icon`s, filled vs outline, same green, same 16px (`store_screen.dart` reviews section). Four stars and five stars differ by one hairline outline. There is no numeral anywhere and no `Semantics` label, so TalkBack announces nothing at all for the rating — the entire content of the review. DESIGN.md's own rule: never encode state by colour alone, pair with label.
- *Fix:* wrap the row in `Semantics(label: '${review.rating} out of 5')` with `excludeSemantics: true`, and print the numeral beside the stars. Same treatment for `_RatingChip` in the header.
- *Suggested command:* `/impeccable audit mobile/lib/features/shop/presentation/store_screen.dart`

**[P2] Reviews are stranded below the entire catalog, and the rating in the header doesn't go there.**
- *Why it matters:* the reviews section is the last child of the same `ListView` as every item. On a store with 40 items it is a 15-second scroll past things you're not buying; in practice nobody reaches it. Meanwhile the header shows "4.3 · 12 reviews" as inert text — the exact affordance a user would tap.
- *Fix:* make the header rating chip a tap target that scrolls to the reviews section, and pin a "Reviews (12)" row at the end of the catalog rather than letting the section merge into the item list.
- *Suggested command:* `/impeccable layout mobile/lib/features/shop/presentation/store_screen.dart`

**[P2] The screen shows no store facts and no cost of delivery.**
- *Why it matters:* `Store` carries `address`, `description` and `category`; the store *card* on the previous screen shows the address, and the store *detail* shows none of it. And the delivery fare is distance-priced server-side, revealed only at checkout — so a customer on a tight budget adds items with no idea whether the total will be 45 or 75 cedis. PRODUCT.md names "intermittent and expensive" as the operating condition; an unpriced basket is the same problem in money.
- *Fix:* a one-line meta row under the store name (address · category), and a delivery-fee estimate on the cart bar or under the header once a dropoff is known.
- *Suggested command:* `/impeccable clarify mobile/lib/features/shop/presentation/store_screen.dart`

#### Persona Red Flags

**Casey (distracted mobile user)** — Thumb-zone is fine; the cart bar is docked at the bottom and the Add targets are 48dp. But: at her system font size the cart total is off-screen behind the overflow stripe. If the catalog fails to load while she's on the tro-tro, there is no retry and no visible back — she has to guess the gesture. Nothing on the screen tells her what delivery will cost before she's three taps deep into checkout.

**Sam (screen reader / low vision)** — The rating in the header and every review's stars announce **nothing**: ten unlabeled `Icon`s with no `Semantics`. The cart bar is an `InkWell` around a `Row` with no button role and no name, so it reads as loose text. The sold-out row's text is 2.2:1 — below AA before she even turns zoom on. The Add button and the stepper are the only two controls here that were done properly.

**Jordan (first-timer)** — Lands on the store, sees no address and no delivery estimate, and has no idea whether "Add" commits him to anything. If the catalog is empty he gets "No items available right now." with no glyph, no explanation and no next step — a dead screen he'll read as the app being broken. He now, at least, isn't invited to write a review he'd be refused for.

**Ama (project persona: on the street in Accra, mid-day sun, prepaid data)** — Derived from PRODUCT.md. She opens the store between errands. The bare spinner tells her nothing about how much is coming, so on a 2-bar connection she can't tell "loading" from "stuck" — the exact anxiety Design Principle 2 exists to remove. In direct sunlight the sold-out row is invisible. And every screen entry re-fetches the catalog with no skeleton and no cached shape.

#### Minor Observations

- `_RatingChip`'s `Row` has `mainAxisSize.min` with a non-flexible `Text`; it fits at 320dp/200% but overflows on anything narrower (a foldable cover screen, a resized multi-window pane). One `Flexible` + ellipsis fixes it.
- `ShopImage` passes no `cacheWidth`/`cacheHeight`, so a full-resolution banner is decoded to draw a 140px strip — on the data budget this app is explicit about, that's the most expensive thing on the screen.
- The store banner is a fixed `height: 140` with no aspect-ratio constraint; a tall or narrow upload gets centre-cropped without the seller ever seeing what was cut.
- The cart bar appears the instant `cart.isEmpty` flips — no transition. The shared `CartBar` rises over 220ms with an ease-out-quart and collapses to zero height, which is what makes it read as "your item went in there" instead of a layout jump.
- `Divider(color: context.soma.border)` between items; the rest of the app uses `divider` for row separators and reserves `border` for enclosing hairlines.

#### Questions to Consider

- The store page is a menu. Why is it a flat list rather than the sections ("Rice dishes", "Sides", "Drinks") the seller almost certainly thinks in — and that `StoreItem.category` is already parsed for?
- What would this screen look like if the *cost of the whole order* were visible from the first tap rather than the last?
- The header carries a rating that leads nowhere and a name that can't be tapped. If the reviews are the trust signal, what are they doing at the bottom of a 40-item scroll?
- `CartBar` has zero callers and `cart_bar.dart`'s doc comment describes the exact bug now live in `_CartBar`. What stops the next merge from doing this again — a widget test that pumps `StoreScreen` with a *filled* cart at 200% font would have caught it.
