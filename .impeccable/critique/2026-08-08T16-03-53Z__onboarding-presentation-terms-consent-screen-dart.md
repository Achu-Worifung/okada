---
target: the scroll-to-agree terms of service
total_score: 20
p0_count: 1
p1_count: 3
timestamp: 2026-08-08T16-03-53Z
slug: onboarding-presentation-terms-consent-screen-dart
---
⚠️ DEGRADED: single-context (this session's harness forbids spawning sub-agents unless the user explicitly asks; Assessment A and B were run sequentially in one context, A completed and recorded before B was started)

**Target:** `mobile/lib/features/onboarding/presentation/terms_consent_screen.dart` (+ `features/support/domain/legal_content.dart`, `features/support/presentation/legal_screen.dart`, `core/router/app_router.dart`)
**Platform:** Android / Flutter · **Register:** product

---

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 2 | 1,421 words / 19 sections with no length signal, no progress, and a scrollbar that only appears mid-drag |
| 2 | Match System / Real World | 2 | Pure legalese, no plain-language summary; "version 2026-08-05" shown to users as a version string |
| 3 | User Control and Freedom | 1 | No decline, no back, no sign-out. The router traps the session; system Back drops out of the app with no warning |
| 4 | Consistency and Standards | 2 | Section headings (14px) are *smaller* than the body they head (16px); bespoke chip outside the app's component vocabulary |
| 5 | Error Prevention | 2 | The scroll gate — a stated liability control — is defeated in one tap by the app's own bypass chip |
| 6 | Recognition Rather Than Recall | 3 | Solid; but no Privacy Policy link and no section index for a 19-section document |
| 7 | Flexibility and Efficiency | 2 | One rigid path; the only accelerator is the one that guts the control |
| 8 | Aesthetic and Minimalist Design | 2 | Box-in-a-screen framing spends ~40% of the display on chrome; the loudest element is the bypass |
| 9 | Error Recovery | 3 | `showErrorSnack` with retry, state preserved, busy ≠ disabled. Genuinely good |
| 10 | Help and Documentation | 1 | No help, no support link, no explanation of any clause. A confused user has nowhere to go |
| **Total** | | **20/40** | **Acceptable — significant improvements needed** |

---

## Anti-Patterns Verdict

**Does this look AI-generated? No.** This is hand-built against a real design system and it shows: tokens read through `context.soma` / `context.text` rather than hardcoded, `PrimaryButton` reused rather than re-rolled, and the comments carry actual reasoning (the 24px fling slack, the `IgnorePointer` on the fade so a drag starting in the strip still scrolls). None of the shared absolute bans fire — no gradient text, no glassmorphism, no side-stripe borders, no eyebrow kickers, no hero-metric template, no identical card grid.

**Deterministic scan:** `detect.mjs --json` on the target returned `[]`, exit 0. **Treat this as no evidence, not as a pass.** The bundled detector's rule engine reads HTML and CSS; pointed at a `.dart` file it has nothing to match on. A clean result here is what an empty scan looks like, not what a clean screen looks like. Every finding below comes from source review, not the detector.

**Visual overlays:** Not available. The target is a Flutter screen compiled to an Android app, not a URL — there is no page to inject `detect.js` into and no live server to start. No user-visible overlay exists in the browser; do not expect one.

---

## Overall Impression

The engineering here is better than the design. The state machine is careful — short documents unlock immediately, a fling that stops a pixel short still counts, busy and disabled are visually distinct, failure retries without losing the read. Someone thought about this.

But the screen has a hole in the middle of it: **the control it exists to enforce doesn't hold.** The comment in `terms_consent_test.dart` says the gate "is a liability control, not decoration" — a user must be *shown* the terms before they get an account. Then `_ScrollCue` puts a green button on screen that scrolls past all 1,421 words in 450ms and unlocks agreement. One tap. It is styled as the most prominent thing on the screen, and it is the only green element while the real primary action sits grey and inert.

The single biggest opportunity: stop treating "read the terms" as a scroll-distance puzzle and start treating it as a reading experience. Give the document the whole screen, tell the user how long it is, summarise it in the app's own plain voice, and let them refuse.

---

## What's Working

**The framing copy is genuinely good.** "They set out how OkadaDrop works and who is responsible when a delivery goes wrong" is direct, honest, and does what PRODUCT.md's voice asks — short verbs, no hype, names the real stake. Most apps write "Please review our Terms of Service." This one tells you why you'd care. Keep it.

**Busy vs. disabled is correctly separated.** `PrimaryButton` keeps the green fill and the Signal Glow while submitting and only swaps the label for a spinner, but drops to a flat `bg-soft` fill with a hairline border when there's nothing behind it. Two different states that most apps collapse into one greyed-out rectangle. The accompanying comment about a flat 0.6 opacity taking the white label to ~2.6:1 shows the contrast reasoning was done, not assumed.

**Failure doesn't cost the user their read.** `_accept` catches, snacks with an `onRetry`, and resets `_busy` in a `finally` — no navigation, so `_reachedEnd` survives. A user who loses signal after seven minutes of reading taps retry instead of starting over. That restraint is easy to get wrong.

---

## Priority Issues

### [P0] The scroll gate is defeated by its own bypass button

**What:** `_ScrollCue` (line 154, 196–271) renders a Signal-Tint chip labelled "Read to the end". Tapping it runs `_jumpToEnd`, which animates to `maxScrollExtent`; the scroll listener fires, sets `_reachedEnd = true`, the chip disappears, and the primary button turns green. Total elapsed: 450ms. Words read: zero.

**Why it matters:** Two separate failures stacked.

*Legally:* the acceptance record written against `termsVersion` is supposed to be evidence the user was shown the document. The test file states this explicitly. A record produced by a one-tap skip button that the app itself put on screen and styled as the most attractive thing on it is materially weaker evidence than one produced by scrolling — arguably weaker than no gate at all, because it manufactures the appearance of informed consent.

*Visually:* the chip is the only green element on the screen while the actual primary action is grey. Signal Green in this system means *go / active / live* (DESIGN.md, "The One Green Rule"), and here it's spent on the shortcut past the thing the screen exists for. A first-time user scanning for "what do I tap" finds the bypass, because you painted it as the answer.

The intent is defensible — the comment says it "keeps the gate reachable for anyone who can't drag-scroll" — but that's solving an accessibility problem with a universal escape hatch. TalkBack users already scroll the `ListView` by swiping through its children; they don't need this. Motor-impaired users need a *slower* path, not an instant one.

**Fix:** Delete the jump-to-end behaviour. Keep the fade (it correctly signals "more below") and replace the chip with a non-interactive progress affordance — either `Scrollbar(thumbVisibility: true)` so the thumb is a persistent progress bar, or a "Section 4 of 19" counter driven off scroll offset. If a genuine no-drag path is needed, make it page-by-page (a "Next section ▾" control that advances one section per tap, so 19 taps still means 19 sections were surfaced) rather than one tap to the end.

**Suggested command:** `/impeccable harden`

---

### [P1] There is no way to say no

**What:** `/onboarding/terms` has no back button, no "Decline", and no sign-out. `app_router.dart:96–100` pins the session here — any other authenticated route redirects straight back. Unlike `LegalScreen`, which has a `SomaBackButton`, this screen has no chrome at all. Android system Back has nothing to pop, so it exits the app.

**Why it matters:** Consent that cannot be refused isn't consent, and this is exactly the screen where that distinction is load-bearing. A user who reads the indemnity clause and the "assumption of risk" section and decides *no* has three options: force-quit, uninstall, or agree to something they don't accept. There is no fourth. This also violates android.md's "System Back always works — never trap the user"; Back currently drops them out of the app silently, which reads as a crash to anyone who isn't sure what happened.

It's worse for the version-bump path. An existing user with deliveries and payment methods on their account opens the app one morning, gets re-detoured here by a version bump, and finds their entire account behind a wall with no exit and no way to reach support.

**Fix:** Add a text button beside or below the primary action: "Don't agree" → confirmation dialog naming the consequence ("You won't be able to use OkadaDrop. You can sign back in and accept any time.") → sign out to `/welcome`. Wrap the screen in a `PopScope` so system Back triggers the same dialog rather than exiting. Both paths lead somewhere the user understands.

**Suggested command:** `/impeccable harden`

---

### [P1] The section headings are smaller than the text they head

**What:** `section.heading` uses `context.text.labelBold` — 14px, w700, ink. `section.body` uses `context.text.body` — 16px, w500, secondary. Every one of the 19 headings is **2px smaller** than its own paragraph.

**Why it matters:** In a 1,421-word document, headings are the entire navigation system — they're how a reader finds "Limitation of liability" again, how they gauge remaining length, and how they build a mental map of a wall of prose. Sized below the body text, they stop reading as structure and start reading as bold sentences. Scanning collapses and the document becomes an undifferentiated block, which is precisely what makes people give up and hunt for the skip button.

It also inverts DESIGN.md's own Weighted-Hierarchy Rule. The rule says importance moves heavier *and* darker; these headings do both but move *smaller*, which cancels it. And it's systemic: `legal_screen.dart:47` has the identical bug, so the Terms and Privacy Policy pages reachable from Account and from the phone screen read the same way.

**Fix:** Move section headings to `titleM` (17px/w700/ink) or `h3` (18px/w800/ink) in both files. Bump the leading gap from 22 to ~28 and the heading-to-body gap stays at 8; the extra space above a heading is what makes it read as a section break rather than an emphasised line.

**Suggested command:** `/impeccable typeset`

---

### [P1] Seven minutes of contract through a window that's 60% of the screen

**What:** The document is 1,421 words across 19 sections — roughly 7 minutes at normal reading speed, and about **5,900dp of content**. It's rendered inside a bordered, tinted, rounded box nested in a screen that also carries an h1, a 4-line paragraph, a hint line, and a 56dp button. On a 412×915dp phone the reading box lands around 559dp tall with ~517dp of visible text, so the user makes **roughly eleven full box-scrolls** while ~40% of the display is permanently occupied by chrome they finished reading in the first three seconds.

**Why it matters:** This is the app's longest single read, and it's happening on the user's own phone, standing on a street in Accra, on data they're paying for. Every element competing with the text costs them a scroll. The frame — `DecoratedBox` + border + `bgSofter` fill + `ClipRRect` — is decoration that buys nothing: nothing else is on the screen for it to be distinguished *from*. It's the "cards are the lazy answer" reflex applied to the one piece of content that most needs room.

There's also no signal of how long the document is. No page count, no section counter, no persistent scrollbar (`Scrollbar` without `thumbVisibility: true` shows the thumb only while dragging on Android, so the one existing progress cue is invisible exactly when a stationary reader wants it). The user is asked to scroll to an end they can't see, with no idea whether it's two flicks or twenty. That's the emotional valley of the whole onboarding flow.

**Fix:** Give the document the screen. Move the title and intro into a `SliverAppBar` that scrolls away, drop the box entirely (the terms are the page, not a widget on it), and pin the hint + button in a bottom bar over the scrolling content. That roughly doubles the reading area. Add `thumbVisibility: true` and a "Section n of 19" readout so distance is always legible.

**Suggested command:** `/impeccable layout`

---

### [P2] The app's one plain-language principle is switched off exactly where it matters

**What:** PRODUCT.md design principle 5 is "Plain and human — direct verbs, everyday language." Principle 3 is "Trust through clarity: handing a stranger your package is the core anxiety." The consent screen answers both with 1,421 words of unmediated legalese: "indemnify and hold harmless", "indirect, incidental, special, consequential, or punitive loss", "as is and as available basis."

**Why it matters:** This is the highest-anxiety moment in the product — the point where the user learns that OkadaDrop is "not a courier", takes no custody of their package, and caps its liability at the fare. Those are genuinely important things for a sender to understand, and the current design guarantees most users won't, because the only way to reach them is to read a contract. The legal text has to stay; the absence of anything alongside it is the design decision, and it's the wrong one. PRODUCT.md's own audience note — "first-time / mixed-literacy users" — makes this sharper.

**Fix:** Add a short plain-language summary above the legal text, clearly marked as a summary and not a replacement: 4–5 lines in the app's own voice. "OkadaDrop connects you with independent riders — we don't carry your package ourselves. If something goes wrong, the rider you booked is responsible, and what you can claim from us is capped at the fare you paid. Don't send anything irreplaceable." Then "The full terms are below." Users who read only the summary understand the deal; users who read everything lose nothing.

**Suggested command:** `/impeccable clarify`

---

## Persona Red Flags

**Jordan (Confused First-Timer)** — Lands on a screen whose only bright, tappable-looking element is "Read to the end", taps it, watches the text blur past, and now has a green button. Jordan has no idea whether they were supposed to read something and no idea what they just agreed to. If Jordan *does* read and hits "indemnify and hold harmless" in the responsibilities section, there is no glossary, no tooltip, no help link, and no support access — help scores 1 for a reason. If Jordan gets nervous and presses Back, the app closes.

**Casey (Distracted Mobile User)** — Seven minutes of reading is longer than Casey's entire uninterrupted attention span. Casey gets a call at section 9. On return, `_reachedEnd` and the scroll offset are gone — no `PageStorageKey`, no persistence — and Casey starts from the top. Second interruption, and Casey finds the skip chip. Casey's thumb reach is fine (button is bottom-anchored, correct) but the "Read to the end" chip sits ~32dp tall against android.md's 48×48dp minimum, so Casey misses it twice before hitting it.

**Sam (Accessibility-Dependent)** — Three specific breaks. (1) The chip is ~32dp tall; below the 48dp floor. (2) `_ScrollCue` wraps `InkWell` in `Semantics(button: true, label: ...)` *without* `excludeSemantics: true` (line 228) — `PrimaryButton` sets it (line 43), so this screen's own sibling component gets it right and this one doesn't; TalkBack can announce both the wrapper label and the inner "Read to the end" text. (3) `_jumpToEnd` animates 450ms across ~5,900dp with no `MediaQuery.disableAnimations` check. PRODUCT.md calls reduced motion non-optional, and a long programmatic scroll is exactly the vestibular trigger the setting exists for.

**Ama (project persona: first-time sender in Accra, mid-range Android, expensive intermittent data, mixed literacy)** — Reads English but not contract English. Needs to understand one thing — *if my documents are lost, who pays* — and that answer is buried in section 11 of 19, in the densest paragraph on the screen. Ama is on a metered connection watching a 7-minute read stand between her and booking a delivery she needs *now*, which is the exact opposite of PRODUCT.md's "speed you can feel." At 200% system font scale (common for this group) the document roughly doubles in height to ~22 box-scrolls.

---

## Minor Observations

- **The unlock moment isn't celebrated.** When `_reachedEnd` flips, the chip vanishes, the hint text swaps, and the button goes green — all with zero transition. This is the screen's single most important state change, and PRODUCT.md principle 2 says state changes should be "obvious, animated, and impossible to miss." It just pops.
- **The hint text gets lighter when it matters more.** Pre-unlock it's `textSecondary`; post-unlock, when it's carrying the legally operative sentence ("By tapping I agree you accept…"), it drops to `textMuted`. Backwards.
- **12px for the one instruction that unblocks the screen.** `context.text.small` is the smallest style in the ramp, carrying the sole explanation of why the primary button is dead.
- **"(version 2026-08-05)"** is a build identifier leaking into user copy. "the terms dated 5 August 2026" says the same thing in the app's voice.
- **No Privacy Policy link.** The route exists and is public (`app_router.dart:43`), the user is creating an account, and this screen never mentions it.
- **Body text sits at the contrast floor.** `textSecondary` #686F7C on `bgSofter` #F2F4F3 measures **4.58:1** — it passes AA (4.5) by 0.08. Not a violation, and DESIGN.md chose it deliberately, but the app's longest and legally most consequential read is set at the lowest contrast the system permits, on a screen whose users are outdoors in daylight. Ink would cost nothing here.
- **`_evaluateFit` runs once.** A font-scale or rotation change after first frame won't re-check whether the document still fits without scrolling.

---

## Questions to Consider

- If the scroll gate can be skipped in one tap, what is it actually buying you — and would a timestamped "shown version X" record plus a genuinely readable document be stronger evidence than a scroll-distance check?
- What would this screen look like if you assumed people *want* to know who's liable when their package is lost, rather than assuming they want to get past it?
- The terms say OkadaDrop is "not a courier" and caps liability at the fare. Is a 19-section contract the right place for a sender to learn that, or should it appear in the booking flow, at the moment they're deciding what to send?
- Why is the document in a box? What would break if the terms were simply the page?
