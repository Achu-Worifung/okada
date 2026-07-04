---
target: critique the whole application
total_score: 25
p0_count: 0
p1_count: 3
timestamp: 2026-07-03T23-52-45Z
slug: mobile-lib-whole-application
---
# Critique — Soma (whole application)

Method: ⚠️ DEGRADED: single-context (harness policy: sub-agents not spawned without explicit user request; Flutter/Dart target unsuited to the DOM detector + browser-overlay pipeline). Design review (A) was completed and committed before the deterministic scan (B) was run, preserving the anti-anchoring order.

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 2 | Tracking hero has no WS connection/reconnect state; map shows no moving rider; status can silently freeze on spotty data |
| 2 | Match System / Real World | 3 | Plain, Ghana-native copy; "Advance status (demo)" dev control leaks into the shipped tracking UI |
| 3 | User Control and Freedom | 2 | No way to cancel a booked/paid delivery — wrong address = trapped |
| 4 | Consistency and Standards | 3 | Cohesive system; selected-state border differs (welcome soft tint-border vs booking full-green); one-off OutlinedButton |
| 5 | Error Prevention | 3 | Good validation, constrained pickers, confirmed destructive actions |
| 6 | Recognition Rather Than Recall | 3 | Recents + carried route summary; no saved recipients/addresses |
| 7 | Flexibility and Efficiency | 2 | Appropriate linear wizard but thin accelerators; no "repeat delivery"/saved recipients |
| 8 | Aesthetic and Minimalist Design | 4 | Genuinely excellent restraint — one accent, one button, flat system |
| 9 | Error Recovery | 2 | Tracking dumps raw `'$e'` with no retry; high-stakes failures use transient snackbars; disabled buttons never explain why |
| 10 | Help and Documentation | 1 | Help/Terms/Privacy all "coming soon"; no contextual help for first-time/mixed-literacy users |
| **Total** | | **25/40** | **Acceptable — polished surface, incomplete high-stakes tail** |

## Anti-Patterns Verdict

**Does this look AI-generated? No.** This is a coherent, restrained product UI with a single committed identity. Consistent component vocabulary (tint-selection cards, one primary button, one field style, shared route-dot language), no gradient text, no glassmorphism, no eyebrow kickers, no lazy identical-card grids. It passes the product slop test: a Bolt/Uber-fluent user would trust it. The only authenticity risk is structural — map + bottom-sheet is the default delivery-app shape, brushing the "generic ride-hail clone" anti-reference — but the green identity, Soma wordmark, and package framing differentiate enough.

**Deterministic scan:** `detect.mjs` returned clean (exit 0) on `mobile/web/index.html` and `mobile/lib`, but this is not a meaningful signal — the detector parses HTML/JSX/CSS and the UI is Dart→canvas. No browser overlay was possible (canvas has no DOM; driving it needs the full backend + web build). Substance is the source review.

## What's Working

1. **Visual consistency & restraint (the standout).** One accent, one primary button, one card pattern, a flat border+tint system with a single signature green glow. On-brand, not slop, and cheap to maintain.
2. **Plain, human, Ghana-native product.** "Where's your package going?", "A rider arrives in ~8 min", +233, 🇬🇭, GH₵, Accra default. Speaks the user's language fluently.
3. **Low cognitive load.** Linear wizard, one clear primary action per screen in the thumb zone, ≤4 options at every decision point, progressive disclosure. Miller's-law clean.

## Priority Issues

**[P1] The tracking hero isn't actually "live."** DESIGN.md names tracking the live-status hero, but: (a) the WebSocket has no connection/reconnect indicator — if data drops (the #1 stated user constraint), the sheet silently shows the last status with no "reconnecting…" and the user can't tell live from frozen; (b) the map shows static pickup/dropoff pins with no moving rider marker, so "In transit" doesn't visibly move; (c) `_ErrorView(message: '$e')` dumps a raw Dart exception with no retry. This is the exact screen carrying the most trust, failing the exact user on the exact network they're on.
- **Fix:** Add a WS connection badge (live / reconnecting / offline) to the sheet; render a rider marker that animates along the route; replace the raw error with a friendly message + Retry.
- **Command:** `/impeccable harden` (states), then `/impeccable animate` (rider motion, status transitions)

**[P1] Accessibility is below the stated WCAG AA bar.** `textMuted` (#9AA0A6) on white is ~2.6:1 (verified) and is used widely for real reading text — place-tile subtitles, nav inactive labels, "Standard SMS rates", size hints, captions. AA needs 4.5:1. Separately, the progress timeline encodes step completion by **color alone** (green vs grey dots/lines, no checkmarks or labels) — violating both a DESIGN.md rule and the stated color-blind requirement. Icon-only controls (notification bell) lack semantics labels.
- **Fix:** Push caption/small text to `textSecondary` (~4.5:1) or darker; add checkmarks/labels to completed timeline steps; add Semantics labels to icon-only buttons.
- **Command:** `/impeccable audit`

**[P1] No way to cancel a booked delivery.** After "Confirm and pay," the tracking screen offers only "Advance status (demo)" and (when delivered) "Done." The backend and entities model a `cancelled` status, but the UI never exposes cancel. A wrong address, wrong recipient, or change of mind after payment leaves the user trapped with no emergency exit.
- **Fix:** Add a "Cancel delivery" affordance (with confirm + any policy) available in the early lifecycle states.
- **Command:** `/impeccable shape` (cancellation flow) → `/impeccable harden`

**[P2] The emotional arc is flat at both the peak and the valley.** Peak-end: "Delivered" is a plain tint background + "Done" — no confirmation of hand-off, no celebration, no rate-your-rider. The end of a trust-based journey should land. Valley: "Finding a rider…" is the highest-anxiety moment (will anyone accept?) and gets a static radar icon — no reassurance, no "N riders nearby," no live ETA.
- **Fix:** Make delivered a genuine moment (confirmation + rate rider); reassure during matching (nearby-rider count, animated search).
- **Command:** `/impeccable delight`

**[P2] Error recovery is thin and silent.** High-stakes failures (payment/booking submit) surface as transient bottom snackbars with no retry button — easy to miss, easy to lose. Disabled primary buttons never say *why* they're disabled (no inline field validation), so a first-timer sees a grey "Continue" and doesn't know what's missing.
- **Fix:** Persistent, actionable error states with Retry for submit/pay; inline validation messages tied to the disabled state.
- **Command:** `/impeccable clarify` (messages) + `/impeccable harden` (states)

## Persona Red Flags

**Sam (Accessibility-Dependent):** Caption/label text at ~2.6:1 fails AA and is used for real content; progress and many selected states lean on color; notification bell is icon-only with no accessible name; disabled buttons give no announced reason. Sam can't reliably read secondary text in daylight or parse delivery progress by screen reader.

**Casey (Distracted Mobile):** Primary actions are correctly bottom/thumb-zone — good. But the booking draft lives only in an in-memory Riverpod controller: if Casey is interrupted and the OS kills the app mid-booking, the entire draft (route, package, recipient) is lost with no resume. Tracking survives (id is in the URL); booking doesn't.

**Jordan (First-Timer):** Clear labels, but disabled "Continue"/"Verify" buttons give no hint about what's missing; "Advance status (demo)" is meaningless-to-alarming for a real user; Help/Terms/Privacy all dead-end at "coming soon," so there's nowhere to turn when confused.

**Ama (project persona — Accra sender on spotty data):** Every network-fragility gap above lands on her hardest: invisible WS disconnect on tracking, raw error dump if the delivery fetch fails, lost booking draft on app kill. The app looks trustworthy but goes quiet exactly when her connection does.

## Minor Observations

- Selected-state border color diverges: welcome `_RoleCard` uses `primaryTintBorder` (soft), booking options use `primary` (full green). DESIGN.md's `card-selected` documents the soft version — pick one.
- The tracking "Advance status (demo)" `OutlinedButton` is the only outlined button in the app — a one-off in an otherwise tight component set (it's demo scaffolding, so scope it out of production builds).
- Package-size options show selection by tint+border+color icon but no explicit check glyph, unlike schedule (check_circle) and payment (radio) — slightly inconsistent selection affordance.
- No saved recipients/addresses or "repeat last delivery" — a natural efficiency win for a courier app used repeatedly.

## Questions to Consider

- What would the tracking screen look like if it *assumed* the network would drop — designed reconnect-first rather than happy-path-first?
- Delivered is the moment users screenshot and remember. What would make it feel like an arrival instead of a dismissal?
- If "Continue" is grey, whose fault does the user think it is — and what one line of text fixes that?
