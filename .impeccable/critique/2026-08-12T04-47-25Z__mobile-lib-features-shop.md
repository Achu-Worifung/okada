---
target: mobile/shop page
total_score: 20
p0_count: 1
p1_count: 3
timestamp: 2026-08-12T04-47-25Z
slug: mobile-lib-features-shop
---
⚠️ DEGRADED: single-context (this session's harness policy forbids spawning sub-agents unless the user asks; Assessments A and B were run inline in one context)

**Target:** `mobile/lib/features/shop` — 6 screens (stores → store → cart → checkout → order status, plus my-orders), 1,885 lines.

#### Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 2 | Order status is a static chip refreshed only by pull-down; no polling, no WebSocket, no timeline. `CircularProgressIndicator` on store/order screens where the rest of the app ships `SkeletonCards`. |
| 2 | Match System / Real World | 3 | Copy is genuinely plain ("Finding a rider", "House / landmark to help the rider find you"). Leaks: `item(s)`, "Card / Mobile Money (Paystack)". |
| 3 | User Control and Freedom | 2 | No line-level remove (the controller has `remove()`; nothing calls it). No undo on the cross-store cart wipe. Delivery location is GPS-only — no way to order to an address you aren't standing at. `store_screen` renders its header *inside* `data:`, so loading and error states have no visible back button. |
| 4 | Consistency and Standards | 2 | Two near-identical steppers (`_Stepper`, `_QtyStepper`), a hand-rolled `_TextField` next to the shared `AppTextField`, `_ErrorBanner` cloning booking's `_PayError`, `_PayOption` cloning `_PaymentOption`, and a hand-built green bar standing in for `PrimaryButton`. |
| 5 | Error Prevention | 1 | Adding from a second store silently destroys the cart. Cancel order fires on one tap, no confirmation. "Place order" is enabled when the quote failed, so the user can commit to an unknown total. |
| 6 | Recognition Rather Than Recall | 2 | "My orders" is a text button in the shop header only — marketplace orders never appear in Activity. No cart badge anywhere outside the store you're in. Order rows carry no date, though `createdAt` is parsed. |
| 7 | Flexibility and Efficiency | 2 | No store search, no catalog search, no reorder, no saved addresses (booking has place search + recents; checkout has neither). |
| 8 | Aesthetic and Minimalist Design | 3 | Restrained and on-system — this is the flow's real strength. Undercut by an imageless catalog (`photoPath`/`logoPath` parsed, never rendered) and a checkout Summary that floats unboxed while the same table on order status sits in a `bgSofter` container. |
| 9 | Error Recovery | 2 | `stores` has a retry. Store detail, my-orders and order status show a bare message with no way back other than system back. Cancel failure goes to a dismissible snackbar. |
| 10 | Help and Documentation | 1 | Zero help in the shop flow. The app has `/support` and a report-a-problem flow; neither is reachable from an order. No explanation of how delivery is priced. |
| **Total** | | **20/40** | **Acceptable — bottom edge. Significant work before users are happy.** |

#### Anti-Patterns Verdict

**Does this look AI-generated?** Not in the way the term usually means. There is no gradient text, no glassmorphism, no eyebrow kickers, no card-grid filler. The screens read as OkadaDrop: flat white, hairline borders, one green, Hanken ramp via `context.text`, no hardcoded colors. On the visual axis it passes.

The tell is structural, and it is the *product*-register slop signature: **scaffold-complete, depth-absent.** Every screen resolves to the same header-row → list → bottom-button skeleton, and the feature rebuilds primitives that already exist one directory over instead of composing them. `_Stepper` and `_QtyStepper` are the same widget written twice, twenty lines apart in sibling files. `_ErrorBanner` is `_PayError` with the empty-message fallback removed. `_TextField` is `AppTextField` minus the `hintStyle` and minus the 58px shared height. Most telling: `StatusTimeline` — animated, checkmarked, `Semantics(label: 'Step N of M')`, reduced-motion-aware — is sitting in `tracking/presentation/widgets/`, and the order status screen ships a static colored rectangle instead.

A user fluent in the category won't call it AI. A reviewer reading the diff will, because the feature was built beside the app rather than out of it.

**Deterministic scan:** `detect.mjs --json mobile/lib/features/shop` → `[]`, exit 0. Not a clean bill of health — the detector parses HTML/CSS and there are zero scannable files in a Dart tree. Treat Assessment B here as manual only.

**Visual overlays:** none. No browser injection is applicable to a Flutter Android target, and no emulator/device screenshot was taken this run — findings below are source-derived, and the ones that need a running app are marked.

#### Overall Impression

The pipes are right. Riverpod wiring is clean, the cart is a proper immutable draft mirroring `BookingDraft`, the API layer matches the app's conventions, and the copy is better than most of what ships in this category. Someone thought about the words.

What's missing is everything after the happy path. This flow currently assumes: you are standing at your delivery address, your quote succeeds, you only ever want one store, you never mistap, and you watch the order status screen with your thumb on the pull-to-refresh. Break any one of those and the flow either loses your work silently or leaves you staring at a chip that never changes.

**The single biggest opportunity:** the order status screen. PRODUCT.md's second design principle is "Live status is the hero" and this screen is the one place in the shop flow where the user is anxious — money is spent, food is being made, a stranger is coming. It's also the one screen with a ready-made answer already built and tested next door.

#### What's Working

1. **The copy.** `OrderStatus.label` maps `ready` → "Finding a rider", not "READY_FOR_PICKUP". "Delivery is added at checkout, based on your address" pre-empts the single most common cart-abandonment question. The address hint asks for a landmark, which is exactly right for Accra. This is voice, and it's consistent with the brand's "plain and human".
2. **Palette discipline.** Not one hardcoded color across 1,885 lines — every fill is `context.soma.*`, every style is `context.text.*`. Green appears only on primary actions, selection, and live status; danger only on cancel and errors. DESIGN.md's One Green Rule and the no-const-color rule are both held, which means the dark scheme comes free.
3. **The checkout's persistent error banner.** Correctly borrowed from the pay step: a payment failure gets a banner that stays, not a snackbar that vanishes. That's the right call at the highest-stakes moment in the flow.

#### Priority Issues

**[P0] Destructive actions with no confirmation and no undo**

`CartController.add()` (`shop_controller.dart:46-56`) wipes the entire cart when the store differs, silently. A user with eight items who taps into another store to compare prices and taps "Add" loses all eight, with no dialog, no snackbar, no undo. `_CancelButton._cancel()` (`order_status_screen.dart:183`) cancels a paid order on a single tap with no confirmation — and it sits directly below where "Track delivery" appears for other orders, so it occupies the muscle-memory position of a safe button.

*Why it matters:* This is the one class of bug users contact support about. Cart loss on a metered connection means re-browsing a catalog they already paid data to load. An accidental cancel on a cash order means a seller has already started cooking.

*Fix:* Material dialog on the cross-store add ("Start a new cart from *Kofi's Kitchen*? Your 8 items from *Ama Provisions* will be cleared") with Cancel / Start new. Material dialog on cancel-order, naming the store and total. Keep the dialog for cancel only — the cart case could alternatively be a snackbar with an **Undo** action, which is the more Material answer and costs the user nothing when they meant it.

*Suggested command:* `/impeccable harden mobile/lib/features/shop`

**[P1] Order status is not live, and the timeline already exists**

`order_status_screen.dart` renders `_StatusBanner` — a static tinted rectangle with one icon and one label. Progress is only visible by pull-to-refresh; there is no polling, no WebSocket, no auto-invalidate. Meanwhile `tracking/presentation/widgets/status_timeline.dart` is an animated multi-step timeline with checkmarks on completed steps, a semantics label announcing "Step N of M", and reduced-motion handling. It is not used here.

*Why it matters:* Direct violation of design principle 2 ("Live status is the hero… never let the user wonder if it's stuck") and principle 1 ("speed you can feel"). A customer waiting on food sees a green box that says "Being prepared" and has no idea whether that's from 30 seconds ago or 30 minutes. There is also no order-placed moment: the success peak of the entire flow is the same rectangle as every other state, which flattens the peak-end curve exactly where it should spike.

*Fix:* Reuse `StatusTimeline` with the six-step `OrderStatus` progression (placed → accepted → preparing → ready → out for delivery → delivered). Add a timer-based refresh on non-terminal orders (30–60s is right for this data cost) or subscribe to the existing delivery channel once `deliveryId` lands. Give the placed→status transition a real arrival moment.

*Suggested command:* `/impeccable animate mobile/lib/features/shop/presentation/order_status_screen.dart`

**[P1] You can only order to where you're currently standing**

`checkout_screen.dart` takes `_location` from `locationServiceProvider.currentLocation()` and nothing else. The typed "Delivery address" field is passed as a display string and is never geocoded — the rider is routed to your GPS fix. If location is unavailable, `Place order` is disabled outright with "Location unavailable — enable it to order." And because the button's only guard is `_location != null`, a *failed quote* still leaves it enabled: the label falls back to plain "Place order" and the user commits without ever seeing the delivery fee or total.

*Why it matters:* Ordering to home while at work, or to a relative's house, is a mainstream case for this product — and the app already solves it in booking with a full destination search and recents. Placing a paid order with an unknown total is the worst version of a trust failure in a flow whose stated job is trust.

*Fix:* Reuse the booking destination-search screen for a "Deliver to" picker; keep current-location as the one-tap default, not the only option. Disable `Place order` while `_quote == null`, and make the quote failure recoverable inline with a Retry rather than only surfacing as a banner.

*Suggested command:* `/impeccable harden mobile/lib/features/shop/presentation/checkout_screen.dart`

**[P1] Tap targets below the Android minimum, and unlabeled for screen readers**

The quantity stepper's `+`/`−` are a 20px icon in 4px padding — a **28dp** target, in both `store_screen.dart:177-184` and `cart_screen.dart:138-145`. `_AddButton` is ~34dp tall (8px vertical padding around a 14px label). Material 3 requires 48×48dp with 8dp separation; PRODUCT.md commits to ≥44px. Neither `+`/`−` carries a `Semantics` label or tooltip, so TalkBack announces an unnamed button — and they sit adjacent, so the two unnamed buttons are indistinguishable.

*Why it matters:* Casey is on a bike-adjacent street corner, one-handed, tapping `−` and hitting `+`. This is the highest-frequency interaction in the whole feature. And it's the one accessibility commitment PRODUCT.md states in hard numbers.

*Fix:* Wrap both glyphs to a 48×48 minimum (`IconButton` with `constraints`, or `SizedBox` + `InkWell`), keep the visual chip the size it is if you like the compactness — the hit area doesn't have to match the paint. Add `Semantics(label: 'Remove one <item name>')` / `'Add one <item name>'`. Same for `_AddButton`.

*Suggested command:* `/impeccable audit mobile/lib/features/shop`

**[P2] The feature rebuilds primitives that already exist next door**

Concrete list: `_Stepper` (`store_screen.dart:164`) and `_QtyStepper` (`cart_screen.dart:125`) are the same component, differing only in a 24px vs 22px count box. `_TextField` (`checkout_screen.dart:410`) reimplements `AppTextField` but **omits `hintStyle`**, so placeholders fall back to Flutter's theme default instead of the audited `textMuted` — DESIGN.md's placeholder rule says "never lighter", and this is the one place in the app where that can't be guaranteed. It also drops the shared `SomaSpacing.fieldHeight` (58px → ~48px), so checkout's fields don't line up with any other form in the app, and fills with `surfaceRaised` where DESIGN.md specifies a white input. `_ErrorBanner` duplicates `_PayError`. `_PayOption` duplicates `_PaymentOption`. `_CartBar` (`store_screen.dart:208`) hand-builds the primary action, so it has no Signal Glow, no busy state, and no `Semantics` — the three things `PrimaryButton` exists to guarantee. `SkeletonCards` is used on two of four async screens; the other two spin.

*Why it matters:* Every one of these is a place where the next theme or a11y fix lands in the shared widget and silently misses the shop. The placeholder-contrast and glow-missing cases are already live divergences, not hypothetical ones.

*Fix:* Extract one `QuantityStepper` into `shared/widgets/`. Swap `_TextField` → `AppTextField`, `_CartBar` → `PrimaryButton`, `_ErrorBanner` → a shared `ErrorBanner` lifted out of `confirm_pay_screen.dart`, spinners → `SkeletonCards`. Also move `money()` out of `booking/presentation/confirm_pay_screen.dart` — four shop files currently import a *screen* to get a currency formatter.

*Suggested command:* `/impeccable extract mobile/lib/features/shop`

#### Persona Red Flags

**Casey (Distracted Mobile User)** — the primary persona for this flow.
- Cart lives in an in-memory `Notifier` with no persistence. Android kills the app while she takes a call; the cart is gone with no trace. `CartDraft` is already immutable with a clean payload serializer — persisting it is nearly free and isn't done.
- 28dp `+`/`−` targets, adjacent, one-handed, outdoors. She will mistap.
- Leaves the store screen to check "My orders" and the cart bar disappears — there is no cart affordance anywhere on the stores list or the orders screen. The only way back to the cart is to remember which store she was in.
- Order status won't move unless she remembers to pull down. She'll keep reopening the app instead, on data she's paying for.

**Riley (Stress Tester)**
- Adds 6 items from store A, taps store B, taps Add → all 6 gone, no dialog, no snackbar, no undo. Reproducible on the first try.
- Turns airplane mode on at the store screen → `CircularProgressIndicator` forever, no error, and because the header lives inside `data:` there's no back button on screen either.
- Lets the quote fail (kills the network after the location fix) → `Place order` stays enabled, label reads plain "Place order", and the order commits at an unknown total.
- Store detail / my-orders / order status errors have no Retry — a transient 500 requires backing out and re-entering.
- `isOpen`, `isDeliverable`, `isAvailable`, `logoPath`, `photoPath`, `createdAt` are all parsed off the wire and rendered nowhere. A store that closes between list-fetch and tap gives the user no signal at all.

**Ama (project persona: everyday Accra sender, mixed literacy, expensive intermittent data)** — derived from PRODUCT.md's Users and Design Principles.
- Browsing a food catalog with no photographs. The model carries `photoPath` and it's never drawn. She's choosing dinner from a two-line text row. (The counter-argument is real — images cost data she's paying for — but the answer is thumbnails with a lazy/low-res strategy, not no images at all, and that trade should be a decision rather than an omission.)
- Nothing in the shop flow explains how delivery is priced. Booking prices by distance server-side; here a number appears at checkout with no "why". Principle 3 is "trust through clarity".
- No help, no "contact the store", no report-a-problem from an order — even though `/support` and the disputes flow both exist in this app.
- `Card / Mobile Money (Paystack)` puts a processor's brand name in a customer-facing choice. She knows "MTN MoMo", not "Paystack".

#### Minor Observations

- `'${order.items.length} item(s)'` (`orders_screen.dart:100`) — the app's own `_CartBar` gets this right two files away: `'item${count == 1 ? '' : 's'}'`.
- Order rows show no date. `createdAt` is parsed and dropped. Two orders from the same store are indistinguishable in the list.
- Checkout's Summary sits unboxed while the identical table on order status sits in a `bgSofter` container. Same content, two treatments.
- Cash on delivery is offered in the shop while `confirm_pay_screen.dart` carries the comment "Cash was retired — everything settles through Paystack". If that's a deliberate marketplace exception, fine; if it's drift, it's a payments inconsistency users will notice across two flows in the same app.
- The cart bar appears and disappears with no transition — an instant layout pop in a brand whose stated personality is momentum. A 200ms slide-up (with a `disableAnimations` cut) is the whole fix.
- `CartController.remove()` exists and is never called. The only way to delete a line is to tap `−` until it vanishes, which for a quantity of 5 is five taps on a 28dp target.
- Empty states: "No items available right now." and "No orders yet." are dead ends. The stores empty state does this well ("Check back soon — sellers are setting up their shops") — the other two should teach or offer a next step the same way.
- No `Semantics` anywhere in the shop tree except what `PrimaryButton` and `SomaBackButton` bring themselves.
- Gutter is 22 across the shop while `SomaSpacing.screenPadding` is 26 and `somaGutter()` exists for tablet/foldable measure — but 22 is used in ~18 other files too, so this is app-wide drift the shop inherited rather than introduced. Worth fixing globally, not as a shop issue.

#### Questions to Consider

- The order status screen is the emotional centre of this flow and it's the flattest screen in it. What would it look like if the *order* got the same treatment the *delivery* already gets?
- Why does buying from a store produce an order that never appears in Activity? A customer who ordered jollof and a customer who sent a document both have "a thing in flight" — is there a reason those live in two different places?
- Booking has a destination search, recents, and saved places. Checkout has a GPS lock and a text box. What justifies the shop flow knowing less about where the user wants things delivered than the delivery flow does?
- The catalog is text-only for data reasons that are never stated. Is that a decision, or did images just not get built?
- If a user's cart survived an app kill, how much of this flow's anxiety would quietly disappear?
