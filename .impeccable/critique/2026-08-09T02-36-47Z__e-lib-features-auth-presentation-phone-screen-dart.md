---
target: the phone number sign-up / log-in screen
total_score: 23
p0_count: 1
p1_count: 3
timestamp: 2026-08-09T02-36-47Z
slug: e-lib-features-auth-presentation-phone-screen-dart
---
⚠️ DEGRADED: single-context (harness policy forbids spawning sub-agents unless the user asks; Assessment A and B were run inline in this context)

**Target:** `mobile/lib/features/auth/presentation/phone_screen.dart` — "Enter your number to sign up or log in"
**Platform:** Android (Flutter) · **Register:** product

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 3 | Busy spinner and retry snack are solid; the inline error is never announced to TalkBack, and nothing says this is step 1 of 2 |
| 2 | Match System / Real World | 2 | Ghanaians write their number as `024…`; the screen silently turns that into `+2330241234567`. The copy also says "at least 9 digits" when the answer is exactly 9 |
| 3 | User Control and Freedom | 3 | Back works, `push` keeps the stack, no trap. The country pill can't be changed — defensible for a Ghana-only product, but it's drawn like a control |
| 4 | Consistency and Standards | 2 | Four patterns the codebase already settled are missing here: `somaGutter`, `ghPhoneToE164`, the 48dp `TextButton` link, the `Spacer` floor |
| 5 | Error Prevention | 1 | No upper length bound, no trunk-zero normalisation, `digitsOnly` mangles a pasted `+233…` |
| 6 | Recognition Rather Than Recall | 3 | Hint shows the format and `+233` stays visible; the rider-vs-sender choice made on screen 01 vanishes here |
| 7 | Flexibility and Efficiency | 1 | No `autofillHints`, no `textInputAction`/submit-from-keyboard, paste of a full number is destroyed |
| 8 | Aesthetic and Minimalist Design | 3 | Calm, on-system, nothing decorative. The largest type on screen spends itself on a greeting instead of the task |
| 9 | Error Recovery | 2 | The snack's Retry is well-reasoned, but for the most likely failure it re-sends the same broken number forever |
| 10 | Help and Documentation | 3 | Terms/Privacy present, SMS-rate note present; no answer to "what if this number isn't mine" |
| **Total** | | **23/40** | **Acceptable — held down almost entirely by input handling, not by craft** |

## Anti-Patterns Verdict

**Does this look AI-generated? No.** This is one of the least sloppy sign-in screens I've read. There is no eyebrow, no card, no gradient, no glass, no hero-metric. The one shadow in the system is where DESIGN.md says it should be. The single tell is structural rather than visual: `Welcome to OkadaDrop` / *"Enter your number…"* / field / CTA is the default sign-in template, and the h1 is a greeting rather than the task — the only place the screen reads as generated rather than authored.

**Deterministic scan**: `detect.mjs --json` on the target returned `[]` (exit 0). This is expected and near-meaningless: the bundled detector is an HTML/CSS rule engine and the parent skill scopes it to web projects. Treat it as "no signal", not "clean".

**Visual overlays**: none. There is no viewable target — this is a Flutter Android surface, and `simulator/` is a backend traffic simulator, not a UI harness. No live server was started and no injection was attempted, so no user-visible overlay exists.

## Overall Impression

Visually this screen is already at the bar the rest of the onboarding flow set. It's calm, it uses the system honestly, and the two most thoughtful things on it — the helper line that *explains* the disabled button, and the retry attached to the failure rather than left for the user to find — are the kind of detail most sign-in screens never get.

The problem is underneath. **This is the least-maintained screen in the onboarding flow, and it's the first field anyone ever types into.** Every fix the neighbouring screens received — the shared gutter, the `Spacer` floor, the 48dp link target, the phone normaliser — landed everywhere except here. The single biggest opportunity is not a redesign; it's importing four decisions this codebase has already made.

## What's Working

- **The helper line does real work.** `_typedButInvalid` swaps "Standard SMS rates may apply." for a specific reason the button is grey. Almost every sign-in screen leaves a disabled CTA unexplained; this one answers before the user asks, and it reserves the same slot so nothing shifts.
- **Retry is on the failure, not somewhere else.** `showErrorSnack(..., onRetry: _continue)` with the comment that requesting a code is idempotent is exactly right for PRODUCT.md's "intermittent and expensive mobile data" user. (It backfires in one specific case — see P0.)
- **The field row is pinned honestly.** Both boxes take `SomaSpacing.fieldHeight` explicitly, with a comment explaining why `CrossAxisAlignment.stretch` is fragile under `IntrinsicHeight`. That's a bug someone already found the hard way and closed properly.

## Priority Issues

### [P0] A number typed the way Ghanaians write it is silently corrupted, and Retry can never fix it

`_e164` is `'+233${_controller.text.replaceAll(RegExp(r'\D'), '')}'` (`phone_screen.dart:37`). Someone typing `024 123 4567` — the form printed on every business card in Accra — produces `+2330241234567`. `_valid` only checks `>= 9` digits, so it passes. The backend pattern is `^\+\d{8,15}$` (`backend/app/modules/auth/schemas.py:9`), so **it passes there too**, and Twilio is asked to text a number that doesn't exist. The user gets a generic snack with a Retry button that resubmits the identical broken number, forever.

The fix already exists in this repo and is already tested: `ghPhoneToE164` in `mobile/lib/shared/utils/gh_phone.dart` strips the trunk zero and a pasted `233`/`+233` prefix, and `test/gh_phone_test.dart:11` asserts exactly this case. The booking flow uses it (`add_drop_screen.dart:144`, `package_screen.dart:63`). Sign-in doesn't.

**Why it matters**: this is the first interaction in the product, it fails for a large share of real users, it fails *silently*, and the recovery affordance makes it worse. Nothing else on this list can be reached by a user stuck here.

**Fix**: call `ghPhoneToE164(_controller.text)` for `_e164` and `ghPhoneLocalDigits(...).length == 9` for `_valid`; add `LengthLimitingTextInputFormatter(10)` so the field accepts a trunk zero without becoming unbounded; and drop `digitsOnly` in favour of a formatter that tolerates a pasted `+233 24 123 4567` instead of flattening it to `233241234567`.
**Suggested command**: `/impeccable harden`

### [P1] The CTA welds itself to the helper text on a small phone — the exact bug the welcome screen has a test for

Line 158 is a bare `const Spacer()`. `Spacer` has no minimum, so once content exceeds the viewport it collapses to zero and the button sits flush against the caption. With `autofocus: true` the keyboard is up on arrival, which removes ~40% of the height immediately — so this is the *default* state on a 320dp phone, and on a 360dp phone at ~150% system font, not an edge case.

The welcome screen hit this, fixed it with `SizedBox(height: SomaSpacing.xl)` before the `Spacer`, and pinned it: *"never lets the CTA weld itself to the content above it"* (`test/welcome_layout_test.dart:155`). The rider intro is pinned too. Phone and OTP were never covered.

**Why it matters**: the gap collapses to less than the gap *inside* the field group, so grouping reads backwards precisely where the screen is most cramped — and Casey, one-handed on the street, is who gets the cramped screen.
**Fix**: `SizedBox(height: SomaSpacing.xl)` before the `Spacer`, and extend the existing widget test to cover `PhoneScreen` and `OtpScreen` at 320×568 and 360×800@2.0.
**Suggested command**: `/impeccable layout`

### [P1] Two tap targets fail Material's 48dp floor, and the app already has the right pattern

`Terms` and `Privacy Policy` are `TapGestureRecognizer` spans inside `context.text.small` — 12sp text, so roughly a 16dp tall hit area. `android.md` sets 48×48dp as the floor and PRODUCT.md commits to ≥44px. Two spans separated by `' & '` also sit well under the 8dp minimum spacing.

The terms consent screen solved the identical problem next door with `TextButton(style: TextButton.styleFrom(minimumSize: Size(88, 48)))` for its Privacy link (`terms_consent_screen.dart:533`). This screen predates that decision.

**Why it matters**: these are the only two links on a legal-consent line. A user who can't hit them can't read what they're agreeing to, and mis-taps land on `Continue` instead.
**Fix**: replace the rich-text spans with a `Wrap` of a `Text` plus two `TextButton`s at `minimumSize: Size(0, 48)`, or keep the spans and raise the line to `caption` (13sp) inside a 48dp-tall `Row`.
**Suggested command**: `/impeccable audit`

### [P1] Nothing here knows the user is on the rider path

Both welcome CTAs route to `/phone`, distinguished only by the `riderIntentProvider` flag they write (`welcome_screen.dart:25-33`). Someone who deliberately tapped **"Ready to earn? Become a rider"** lands on a screen headed `Welcome to OkadaDrop` with copy about signing up, and no trace of the choice they just made. They find out whether it stuck three screens later.

**Why it matters**: this is the working-memory failure on the cognitive-load checklist — the only one this screen fails. It's also a trust cost at the exact moment the product is asking for a phone number: a rider applicant who sees no acknowledgment reasonably wonders whether they're in the right flow, and backing out to check re-triggers the whole intent dance.
**Fix**: read `riderIntentProvider` and swap the heading — `What's your number?` for senders, `Let's get you riding` (or similar) for the rider path, with a caption naming the next step. One line of state, no new screen.
**Suggested command**: `/impeccable clarify`

### [P2] The screen hardcodes `26` where the flow now uses `somaGutter`

`EdgeInsets.fromLTRB(26, 6, 26, 26)` at line 74. `somaGutter(context)` exists precisely for this and is used by welcome (`welcome_screen.dart:70`) and by the terms screen, whose comment says it is *"shared with the permission primers next door in the flow — two consecutive onboarding screens disagreeing about their measure was visible on any tablet."* Phone and OTP are that disagreement now. On an 841dp foldable inner display the field row and body run the full width instead of holding `maxTextColumn`.

**Fix**: `somaGutter(context)` on both horizontal edges of `phone_screen.dart` and `otp_screen.dart`.
**Suggested command**: `/impeccable adapt`

## Persona Red Flags

**Casey (Distracted Mobile User)** — the primary persona for this screen, per PRODUCT.md's "on the street, on their own phone."
- No `autofillHints: [AutofillHints.telephoneNumberDevice]`, so Android can't offer the number that is *literally in the SIM*. Casey types 9 digits one-handed instead of tapping once.
- No `textInputAction: TextInputAction.done` / `onSubmitted`, so the keyboard's action key does nothing and the thumb has to travel to a CTA that may be behind the keyboard.
- On a 320dp phone the CTA is welded to the helper text (P1) — the smallest screen gets the worst layout.
- Nothing is preserved: leaving and returning drops the typed digits entirely.

**Jordan (Confused First-Timer)**
- Types `0241234567` because that's how the number is written on their own SIM pack, gets a generic failure, taps Retry, gets it again. There is no path out of this by trial and error, because the input *looks* accepted.
- The `🇬🇭 +233` pill has a border, a radius and a field's height — every visual signal of a dropdown — and does nothing when tapped. Jordan taps it, nothing happens, and now doubts the rest of the screen.
- `Welcome to OkadaDrop` is the biggest text on screen and answers nothing. The instruction is in the 16sp grey line below it.
- "at least 9 digits" reads as *type as many as you like, minimum 9*, which is both wrong and the source of the bug.

**Sam (Accessibility-Dependent User)**
- The `TextField` has no `labelText` and no `Semantics` label. TalkBack announces the hint `24 123 4567` and nothing else — no "phone number", and no indication that `+233` is prepended from a separate box beside it.
- The inline error at line 150 changes text and colour with no `liveRegion` and no `SemanticsService.sendAnnouncement`. The terms screen announces its one state change (`terms_consent_screen.dart:193`); this one is silent, so a screen-reader user hits a disabled `Continue` with no idea why.
- The error is carried by a colour swap plus a text swap in the same slot — the text does the work, which is correct, but the colour is the only *persistent* signal and there's no icon beside it.
- Both legal links are under the 48dp target (P1).

**Ama (Accra sender, first booking — derived from PRODUCT.md)**
- Everything above compounds: she's outdoors, on data she's paying for by the megabyte, and the failure mode costs her a paid SMS attempt that was never going to arrive.
- The screen never says how long the code takes or what happens if it doesn't come. "Standard SMS rates may apply." is the only thing said about a step she has to trust.

## Minor Observations

- The hint `24 123 4567` is space-formatted but typing produces an unbroken run of digits. Either format as the user types or drop the spaces from the hint.
- `_busy` disables the button but leaves the `TextField` editable during the request; a user can change the number mid-flight and land on `/otp` with a stale `phone` query param.
- `Text('Welcome to OkadaDrop', style: context.text.h1)` — screen 01 has already said this, in bigger type, thirty seconds ago. The h1 slot on screen 02 should carry the task.
- The vertical rhythm uses raw `32 / 10 / 30 / 14 / 16` where the app has an `xs…xxl` ladder (`6 / 10 / 14 / 18 / 24 / 32`). `30` and `16` are off-ladder; welcome and terms are entirely on it.
- No indication this is the first of two steps. OTP is a second screen the user hasn't been told about.
- OTP has every one of the structural findings here (hardcoded `26`, floorless `Spacer`, off-ladder spacing). Fix the pair together.

## Questions to Consider

- The country pill can't be tapped. Is Ghana-only permanent? If so it should stop looking like a control — drop the border and set it as a prefix inside the field, which also buys ~60dp back for the number.
- What does the biggest type on this screen owe the user? `Welcome to OkadaDrop` is a greeting on the screen where they're being asked to hand over a phone number to strangers. What if the h1 were the question — `What's your number?` — and the reassurance moved into the line below it?
- Sign-up and log-in are the same screen here, which is a genuinely good call. Does the copy earn it, or does "sign up or log in" just push the ambiguity onto the user to resolve?
- `welcome_layout_test.dart` pins the welcome screen's spatial invariants and caught real regressions. Why does the screen with an actual input have no test at all?
