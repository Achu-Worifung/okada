---
target: welcome to okadadrop page
total_score: 22
p0_count: 1
p1_count: 2
timestamp: 2026-08-08T23-06-39Z
slug: lib-features-auth-presentation-welcome-screen-dart
---
⚠️ DEGRADED: single-context (harness policy forbids spawning sub-agents unless the user asks; Assessments A and B were run sequentially in this context, A completed before detector/render evidence entered synthesis)

**Target:** `mobile/lib/features/auth/presentation/welcome_screen.dart` (Screen 01, the brand/value-prop screen). Note: the string "Welcome to OkadaDrop" is actually the H1 of `phone_screen.dart` — see Priority Issue 5.

**Evidence:** source read (welcome, phone, router, palette, colors, typography, primary_button, map_marker_icons); five renders via a throwaway golden harness with the real bundled Hanken Grotesk — light/dark at 360×800, 320×640, 412×915, and 360×800 at 200% Android font scale. Harness and goldens deleted; tree is clean.

---

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 2 | No "you are here" for a multi-step onboarding; two CTAs give visually identical, unsignposted outcomes |
| 2 | Match System / Real World | 3 | Plain, human copy in the right register; "okada", "Ready to earn?" land correctly |
| 3 | User Control and Freedom | 2 | No explicit "Log in" for a returning signed-out user; the rider link is a one-way door into the sender flow |
| 4 | Consistency and Standards | 2 | Two labels, one destination; next screen's H1 duplicates this screen's identity; hero paints origin/destination green where the real map paints them Ink; below Material's 48dp target |
| 5 | Error Prevention | 2 | The UI actively invites the rider mistake and has no guardrail against it |
| 6 | Recognition Rather Than Recall | 3 | Everything visible and labelled, text beside icons; no hint that "Get started" costs a phone number |
| 7 | Flexibility and Efficiency | 2 | One path, which is fine — except the screen advertises a second audience it cannot route |
| 8 | Aesthetic and Minimalist Design | 3 | Genuinely clean and on-brand; costed by ~290dp of dead space and a stock Material glyph as the logo |
| 9 | Error Recovery | 2 | No error surface exists here; the wrong-door problem has no recovery path |
| 10 | Help and Documentation | 1 | No help, no support, no "what can I send", no safety or payment reassurance anywhere |
| **Total** | | **22/40** | **Acceptable — significant improvements needed** |

**Cognitive load: low (0 checklist failures).** Single focus, one decision, two options, nothing to hold in working memory. The problem on this screen is never overload — it's that one of the two options is wrong.

---

## Anti-Patterns Verdict

**Does this look AI-generated?** Mostly no, and that's earned. The hand-painted `CustomPaint` route hero with an eased draw-in, the disciplined single-green palette, and the copy that says something specific ("Book an okada rider in seconds") all read as authored. There is no gradient text, no glass, no eyebrow kicker, no card grid, no hero-metric block. It passes the shared absolute bans cleanly.

Three tells remain:

- **The logo is a stock Material glyph.** `Icons.inventory_2_outlined` in a rounded green square is the starter-kit brand mark. On the one screen whose entire job is identity, the brand mark is a default from the icon font.
- **The composition is the default onboarding template.** Logo top-left → hero image → headline → subcopy → `Spacer()` → full-width CTA → small text link. Nothing about the arrangement is OkadaDrop's.
- **The illustration is generic-map-shaped.** Seven rounded rectangles and a bezier is the "abstract city" every delivery app ships. It's well made; it isn't distinctive, and it has no roads, no coastline, no Accra.

**Deterministic scan:** `detect.mjs` returned `[]` / exit 0 on the target. **This is not a clean bill of health** — the bundled detector reads HTML/CSS and has no rules for Dart, so the empty result means "nothing scannable," per the skill's own web-only note for native platforms. All deterministic evidence below came from the render harness instead.

**Visual overlays:** not attempted. Browser injection does not apply to a Flutter Android target; the equivalent deterministic evidence is the five renders, including the overflow exception captured at 200% font scale.

---

## Overall Impression

This is a good screen with one broken promise and one accessibility failure.

What lands: the route drawing itself from pickup to pin, in the app's one green, is exactly the product's thesis told as an image — "your package, moving, live" — and it arrives before a single word is read. The type ramp is confident, the palette is disciplined, the copy is short and human. Against the four anti-references in PRODUCT.md, it is none of them.

What doesn't: **the screen advertises two audiences and can only serve one.** "Become a rider" calls `context.push('/phone')` — byte-for-byte the same destination as "Get started" (`welcome_screen.dart:64` and `:70`). Rider intent is never captured, so a would-be rider is delivered to the sender home and must find Account → Switch role, seven-plus unmarked steps later, to arrive where the link implied they'd go.

The single biggest opportunity is the 290dp void in the middle of the screen. On a 412×915 phone, a third of the composition is empty. That space is precisely where the trust content is missing — the app's own PRODUCT.md says the core anxiety is handing a stranger your parcel, and this screen currently says nothing at all about safety, price, or payment.

---

## What's Working

1. **The hero is a real idea, executed properly.** A hand-painted route that draws from origin to destination in Signal Green, on `easeOutQuart`, is the product promise as motion rather than decoration — and `didChangeDependencies` checks `MediaQuery.disableAnimations` and lands on the finished illustration instead of animating (`welcome_screen.dart:138`). That is the reduced-motion contract honoured properly: the content is never gated on the animation, so the illustration is complete whether or not it plays.

2. **The primary action is unmistakable, and its states are thought through.** 56dp, full width, Signal Green, and the app's only shadow. `PrimaryButton` distinguishes busy from disabled (busy keeps the green and the glow, disabled goes to a flat soft fill with a muted-but-still-AA label), interpolates fill, hairline, glow and label on one 240ms driver so they don't race, uses `minHeight` rather than a fixed 56 so a scaled label grows the button, and carries a `Semantics` name through the busy swap. Most apps ship half of that.

3. **The colour system is load-bearing and documented.** `#008048` was deepened specifically because it has to clear AA in both directions — as a fill under a white label and as small text itself — and both schemes are covered by `test/theme_test.dart`. Body copy at `#686F7C` on white is ~4.9:1. The dark scheme flips `onPrimary` to near-black rather than keeping white on the lifted green. This is the part of the codebase most teams get wrong and this one didn't.

---

## Priority Issues

### [P0] "Become a rider" is the same button as "Get started"

Both CTAs call `context.push('/phone')`. There is no `intent` parameter, no role capture, nothing carried through auth. A rider who taps the link lands in the sender signup, completes phone → OTP → terms → name, and arrives at the sender home. The only route to rider status is `account_screen.dart:203` → Switch role, which they have no reason to look for. Meanwhile `/rider`, `/rider/verification` and `/rider/earnings` all exist in the router.

**Why it matters:** For the second of the two audiences the screen names out loud, the primary task cannot be completed from the door the screen offers. It is also a trust failure in a product whose stated job is trust: the first tap the app ever asks for does something other than what it says.

**Circumstantial evidence this is vestigial:** DESIGN.md documents a "recommended *role card* on welcome" using Tint Border for emphasis. No role card exists in the code. The role selection was removed and this link is what was left behind — which is also why the doc and the screen have diverged.

**Fix:** Pick one, don't split the difference. Either (a) carry the intent — `context.push('/phone?intent=rider')`, thread it through OTP and onboarding, and land the user on `/rider/verification` instead of sender home; or (b) if rider signup genuinely isn't ready, replace the link with honest copy that says where riders sign up, and stop advertising a door that isn't there.
**Suggested command:** `/impeccable shape` (route the rider intent through the auth flow), then `/impeccable clarify` for the copy.

### [P1] At 200% Android font scale the screen breaks in two ways

Rendered at `textScale: 2.0`, 360×800:
- The secondary row throws `A RenderFlex overflowed by 152 pixels on the right.` The `Row` at `welcome_screen.dart:76` is `mainAxisSize.min` with two unwrapped `Text` children; "Ready to earn? Become a rider" cannot fit and has nowhere to go.
- The primary CTA is pushed entirely below the fold. The hero holds its full `AspectRatio(1.6)` height while the type doubles, so "Get started" is off-screen on arrival. The screen does scroll, so it is recoverable — but the first thing a low-vision user sees is a screen with no visible action.

**Why it matters:** Android font size is an accessibility setting, not a preference, and 200% is a supported value. `PrimaryButton` was carefully built to survive it; this screen undoes that work around it.

**Fix:** Wrap the secondary row (`Wrap` with `alignment: WrapAlignment.center`, or a `Text.rich` with an inline `WidgetSpan` for the arrow so it wraps as text). Collapse the hero above ~1.5× scale — drop the `AspectRatio` to a capped `maxHeight`, or hide the illustration entirely and let the type carry the screen.
**Suggested command:** `/impeccable adapt`

### [P1] The secondary link is a 32dp target and doesn't announce itself as tappable

The `InkWell` at `welcome_screen.dart:68` wraps `EdgeInsets.symmetric(horizontal: 8, vertical: 6)` around 15sp text — roughly 32dp tall against Material 3's 48×48dp minimum. It's also a bare `InkWell` around two `Text` widgets with no `Semantics(button: true)`, so TalkBack reads the words and never says they can be pressed.

**Why it matters:** Two failures in one element, for two different users. Casey, thumb-only on a moving tro-tro, misses a 32dp target. Sam, on TalkBack, doesn't know it's an action at all. Both are for the audience the app is least able to lose.

**Fix:** `vertical: 14` gets it to 48dp; wrap in `Semantics(button: true, label: 'Become a rider')`. If the copy is split across two `Text` runs for emphasis, merge them semantically so the label reads as one phrase.
**Suggested command:** `/impeccable audit`

### [P2] A third of the screen is empty, and the missing trust content belongs in it

The single `Spacer()` at `welcome_screen.dart:60` dumps all vertical slack into one gap. Measured: ~200dp of void at 360×800, ~290dp at 412×915 — the composition is anchored at both ends with nothing between.

Separately, PRODUCT.md is explicit: *"the core anxiety is handing a physical thing to a stranger; the product's job is to make that feel fast, legible, and safe."* This screen sells speed three times ("in seconds", "real time", the animated route) and safety zero times. Nothing about verified riders, live tracking as protection, cash or MoMo, or what a delivery costs. The two problems solve each other.

**Why it matters:** By peak-end, the peak is the hero and the end is a link that lies. There is no reassurance at the highest-stakes moment in the funnel — the point where a first-timer decides whether this app is real.

**Fix:** Put two or three trust proofs in the void — verified riders, live tracking, "pay cash or MoMo on delivery". Resist the identical-card-grid reflex; three tight rows with green glyph chips (the Place Tile vocabulary the app already owns) will do it. Then rebalance the remaining slack rather than leaving one `Spacer` to absorb it all.
**Suggested command:** `/impeccable layout`, then `/impeccable clarify` for the proof copy.

### [P2] The hero teaches a colour language the real map then contradicts

In `_RouteHeroPainter`, the pickup dot and the destination pin are both painted `palette.primary` (`welcome_screen.dart:232`, `:246`). But `map_marker_icons.dart` — and DESIGN.md's Map marks rule — paint origin as an **ink** ring, destination as an **ink** pin, and reserve green for the rider pip, *"the only mark that moves and the only one that is ever green."*

So the first map a user ever sees has three green marks, and the next one has one. The pickup dot's white ring also disappears in dark, where `palette.surface` (`#171C1A`) sits ~1.06:1 against `mapBase` (`#1A211D`).

**Why it matters:** This is the screen that teaches the vocabulary. Green here means "endpoint"; green on the tracking map means "your rider, right now." Getting that backwards on screen one costs a little of the legibility the tracking screen is depending on.

**Fix:** Repaint both endpoints in `palette.ink` and let the drawn route be the only green — which also makes the animation read as *the green thing moving*, exactly as it will on the live map. Give the origin dot an ink ring so it survives dark.
**Suggested command:** `/impeccable polish`

---

## Persona Red Flags

**Jordan (Confused First-Timer)** — Sees two actions and can't tell them apart, because they aren't different; picks "Get started", is immediately asked for a phone number with no prior warning that a phone number was the price of entry. No help link, no support, no "what can I send", no indication that this is step 1 of 5. Terms and Privacy don't appear until the *next* screen, so the first commitment is made blind. Nothing on the screen answers "is this real, and is my parcel safe."

**Casey (Distracted Mobile User)** — Well served by the primary button: bottom of screen, thumb zone, 56dp, unmissable. Fails on the secondary: a 32dp target directly under a 56dp one, one-handed, on the move. At 200% font scale — which plenty of phones ship at — the primary action isn't on screen when the screen opens.

**Sam (Accessibility-Dependent)** — Reduced motion is honoured properly, and contrast is genuinely well managed in both schemes. Three gaps: the `CustomPaint` hero has no semantics at all (fine as decorative, but it should be explicitly `ExcludeSemantics` rather than accidentally silent); the rider link isn't announced as a button; and at 200% scale a `RenderFlex` overflow means part of that link is clipped off the right edge and unreachable.

**Kofi (the would-be rider — project persona from PRODUCT.md)** — Sees "Ready to earn? Become a rider", taps it, and the app quietly hands him the sender signup. He completes four screens of onboarding, lands on a sender home with a "Where to?" field, and has no way to know that Account → Switch role is what he actually wanted. He is the one user on this screen who cannot complete his task, and the screen invited him personally.

---

## Minor Observations

- **`phone_screen.dart:80` sets `Text('Welcome to OkadaDrop', style: h1)`** — the literal "welcome" heading is on the screen *after* the welcome screen. Two identity moments back-to-back; the second should be the task ("What's your number?"), not a second greeting.
- **`'Send anything,\nacross the city.'` hardcodes its line break.** It's tuned for 360dp at 1× and fights the wrap everywhere else — at 200% scale it becomes four ragged lines. Let it wrap.
- **"Send anything" is an overclaim** for a service that certainly has prohibited items. Cheap to fix, and honesty is the brand.
- **No "Log in" affordance.** A returning user who logged out lands here and sees only "Get started". `phone_screen.dart` says "sign up or log in" — but they have to tap the wrong-sounding button to find that out.
- **The logo mark is `Icons.inventory_2_outlined`.** Anything drawn — even a simple custom glyph — beats a Material default on the brand screen.
- **The green glow renders as a hard band under the button** in the 360×800 light capture (visible as a distinct green shelf rather than a diffuse lift). Worth eyeballing on device; a 22px blur at a 10px offset behind an opaque 56dp fill leaves most of the blur below the button rather than around it.

---

## Questions to Consider

- If you deleted the rider link entirely, what would this screen lose? If the answer is "nothing, riders are recruited through WhatsApp anyway" — delete it. A door that doesn't open costs more than no door.
- The hero says "fast." What on this screen says "safe"? PRODUCT.md names trust as the core anxiety and this screen doesn't address it once.
- What if the route kept drawing? The animation runs 1100ms and stops forever. A slow loop, or a rider pip travelling the line, would make the screen feel *alive* rather than *finished* — which is the brand adjective PRODUCT.md actually picked.
- Could the illustration be Accra? Seven rounded rectangles is any city. A recognizable coastline, or real street geometry, would make the screen unmistakably this product's — and would answer the "generic map" tell for free.
