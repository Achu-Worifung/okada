---
target: the allow notification and location page
total_score: 18
p0_count: 2
p1_count: 2
timestamp: 2026-08-09T01-36-10Z
slug: ing-presentation-permission-onboarding-screen-dart
---
⚠️ DEGRADED: single-context (this session's operating instructions forbid spawning sub-agents unless the user asks; Assessment A and B were run sequentially in one context)

**Target:** `mobile/lib/features/onboarding/presentation/permission_onboarding_screen.dart` — the two-step permission primer (location, then notifications) shown after terms + name.

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 1 | The permission result is never read or shown. The button can do literally nothing and the screen still advances as if it worked. |
| 2 | Match System / Real World | 3 | Copy is mostly plain and benefit-led. "Stay in the loop" is idiom in an app that promises mixed-literacy legibility. |
| 3 | User Control and Freedom | 2 | "Not now" exists and isn't a dark pattern — good. But no Back between step 1 and 2, and the decision can never be revisited anywhere in the app. |
| 4 | Consistency and Standards | 2 | "Enable location" vs "Turn on notifications". Action-title vs benefit-title. Hardcoded 26 gutter where the sibling terms screen uses a responsive 560 column. |
| 5 | Error Prevention | 1 | No status pre-check before asking; spends Android's permanently-denyable ask with no guard; a second, unprimed notification ask fires two screens earlier. |
| 6 | Recognition Rather Than Recall | 3 | Illustration + reason + action at the point of decision. Nothing to memorize. Genuinely solid. |
| 7 | Flexibility and Efficiency | 2 | Two forced screens even when both permissions are already granted. |
| 8 | Aesthetic and Minimalist Design | 3 | Clean, one idea per screen, one primary action. Loses a point to the stacked greeting+title h1 and the layout jump between steps. |
| 9 | Error Recovery | 0 | There is no error state. Denial, permanent denial, and a platform throw are all treated identically as success, and swallowed. |
| 10 | Help and Documentation | 1 | No "you can change this later in Settings", no path to app settings, no statement of what breaks if you decline. |
| **Total** | | **18/40** | **Poor band — but see note** |

**Note on the score.** The band label overstates it. Visually and structurally this screen is above average: the layout is clean, the copy is mostly good, the theming is disciplined. The 18 is dragged down by one failure mode showing up in four heuristics — the screen requests permissions and never looks at the answer. That is roughly fifteen lines of code, not an overhaul.

## Anti-Patterns Verdict

**Does this look AI-generated? No.** This is the strongest thing about the screen. The greeting beat ("Great to meet you, Kwame."), the reason-before-the-ask structure, the progress bar drawn as segments rather than dots, and the single green primary with the Signal Glow all read as decided rather than defaulted. No gradient text, no glass, no card grid, no uppercase eyebrow, no hero-metric. Colors and type come entirely through `context.soma` / `context.text`, so dark mode is correct for free. The illustrations carry alpha, so they sit on either scheme.

**Deterministic scan:** `detect.mjs` returned `[]` on `mobile/lib/features/onboarding`. This is not a clean bill of health — the detector reads HTML/CSS and this is a Flutter target, so it had nothing to score. Treat Assessment B here as manual + asset inspection, not as a passing automated scan.

**Visual overlays:** not available. Native Android target; no browser surface to inject into.

## Overall Impression

This is a well-crafted primer screen wrapped around a broken transaction. Everything the user sees is considered; everything that happens after they tap is discarded. `_allow()` calls `permission.request()`, throws the result away, and advances. The screen cannot tell the difference between "granted", "denied", "permanently denied, no dialog was even shown", and "the plugin threw" — all four end with the same forward step and the same silence.

That matters more here than on a generic app, because both permissions are load-bearing for the product's own stated hero: location is how a pickup point gets set, and notifications are how "live status" reaches a user who has closed the app. A sender who declines gets no warning, no consequence, and no second chance.

The single biggest opportunity: make the screen respond to the answer. Everything else on this list is smaller.

## What's Working

1. **The primer pattern itself is right, and the reasons are good ones.** "so your package moves the moment you book" and "no need to keep the app open" are concrete user benefits, not permission-speak. Most apps ship "We need location to provide services." This is better than that.

2. **"Not now" is honest.** It is present, it is real, it is legible (`textSecondary` on white ≈ 4.9:1, clears AA at 15/600), and it is disabled while busy so it can't race the OS dialog. Plenty of onboarding flows hide the skip or grey it into invisibility. This one doesn't.

3. **Theming is fully correct.** Not one hardcoded color or text style — `context.soma` and `context.text` throughout, so the light/dark switch and the type ramp both work with no special-casing. `PrimaryButton` behind it honors `disableAnimationsOf` and names itself for screen readers while busy. The system discipline DESIGN.md asks for is actually being kept here.

## Priority Issues

### [P0] The screen never reads the permission result — so the button can be dead and nothing says so

`_allow()` (line 49) awaits `permission.request()`, discards the `PermissionStatus`, and calls `_advance()`. Three concrete failure paths, all silent:

- **Already granted** (reinstall, or a user who granted earlier): `request()` returns instantly, no dialog. The user taps "Enable location", nothing visibly happens, the screen flips.
- **Permanently denied** (Android 11+: the user has declined twice): `request()` returns instantly, no dialog, ever. Same dead tap. This is the most common way a real user meets this screen after a first bad experience.
- **Denied**: the screen congratulates itself and moves on. The user believes location is on. It isn't.

**Why it matters:** the one interaction the screen exists for is unfalsifiable. A user tapping a button that produces no visible effect concludes the app is broken — which is exactly the trust the product is trying to buy in this flow. And because nothing is recorded, the app has no idea downstream whether it has location or not.

**Fix:** check `status.isGranted` before showing each step and skip it if already held. Read the returned status: on `granted`, advance with a brief confirmation (the segment turning green is enough). On `denied`, stay on the step and swap the body copy for what breaks ("Without location you'll have to type your pickup address every time") plus a secondary "Continue anyway". On `permanentlyDenied`, replace the primary with "Open settings" wired to `openAppSettings()` — the current button physically cannot do what its label says.

**Suggested command:** `/impeccable harden`

### [P0] The notification dialog fires two screens before the screen that explains it

`main.dart:56-58` calls `pushServiceProvider.syncToken()` the instant `authControllerProvider` goes from no-user to user. `PushService.syncToken()` calls `FirebaseMessaging.requestPermission()` — which on Android 13+ raises the POST_NOTIFICATIONS system dialog. The router (`app_router.dart:100`) sends that same freshly-authenticated user to `/onboarding/terms`.

So the real sequence for a new Android user is: sign in → an unexplained "Allow OkadaDrop to send you notifications?" dialog lands on top of the terms document → they dismiss it mid-read → terms → name → and *then* the beautifully written "Stay in the loop" primer appears, whose button calls `Permission.notification.request()` on a permission that has already been answered once. Combined with the P0 above, that tap does nothing and the screen closes onboarding.

**Why it matters:** priming exists precisely to stop the OS dialog arriving cold. This race defeats the notification half of the screen for every new Android user, and it burns one of the two asks Android grants before permanent denial. It also means the user answers a question about notifications while reading a legal document.

**Fix:** move `syncToken()`'s permission request out of the auth listener. Either gate the call on `!auth.needsOnboarding`, or split `PushService` into `registerToken()` (safe at sign-in) and `requestPermission()` (called only by this screen). The token fetch can wait the ten seconds.

**Suggested command:** `/impeccable harden`

### [P1] Declining is permanent — there is no way back to either permission, anywhere

`completeOnboarding()` flips `needsOnboarding` false and the router never routes here again. `mobile/lib/features/account/` has no notification or location setting — the account screen has nothing on either subject. So a user who taps "Not now" twice (entirely reasonable, on the street, mid-task) has silently and permanently opted out of the app's live-status hero with no in-app route back. Their only recourse is Android system settings, which the app never mentions or links.

**Why it matters:** "Not now" is a promise of *later*. There is no later. That makes the honest-looking skip button quietly dishonest.

**Fix:** add a Notifications + Location row to Account that shows current status and deep-links to `openAppSettings()`. Second, when the sender first opens the tracking screen without notification permission, offer a single inline nudge (a dismissible row, not a modal) — that is the in-context moment where the value is obvious.

**Suggested command:** `/impeccable onboard`

### [P1] No Back between the two steps, and the only escape is at the top of the screen

`_step` is plain widget state with no `PopScope`. On step 2, the Android Back gesture doesn't return to step 1 — with `context.go` there is nothing beneath this route, so Back leaves the app. `reference/android.md` is explicit: System Back always works, and predictive Back must be honored. Separately, "Not now" sits pinned top-right (line 100) while the primary sits at the bottom — the escape hatch is the one control a one-handed user on a 6.5" phone can't reach, on a screen designed for exactly that user.

**Why it matters:** a two-step flow where step 2 can't return to step 1 is a trap, and Android users read a non-functioning Back as a broken app rather than a design choice.

**Fix:** wrap in `PopScope(canPop: _step == 0)` with `onPopInvoked` decrementing `_step`. Move "Not now" to a text button directly beneath the primary button, where the thumb already is and where its relationship to "Enable location" is legible as the alternative choice.

**Suggested command:** `/impeccable adapt`

### [P2] 1.06 MB of illustration, upscaled anyway, for a screen shown once

`location.webp` is **813 KB** and `notification.webp` is **272 KB** — both 400×400 with alpha. 813 KB for 160,000 pixels is roughly 5 bytes per pixel, worse than uncompressed RGBA; that file is effectively unencoded. Meanwhile `Image.asset` renders it at `height: 240` with no `cacheHeight`, so the full-resolution bitmap is decoded into memory — and on any 3× phone, 240 logical px is 720 device px, so a 400 px source is being *upscaled 1.8×*. The hero image of the screen is both the heaviest asset in the app and visibly soft. (There are 507-byte and 1.7 KB SVG versions of the same two illustrations sitting unused in the same folder.)

**Why it matters:** PRODUCT.md's fourth design principle is "Built for real conditions… lean assets" for users on expensive, intermittent data. A megabyte of APK for two one-time images is the exact thing that principle names.

**Fix:** re-encode both at 2× the display size (≈720×720) as lossy WebP with alpha — these should land at 30-60 KB each. Pass `cacheHeight` so decode matches display. Or switch to the SVGs already in the repo via `flutter_svg`, which is 2 KB total and sharp at any density.

**Suggested command:** `/impeccable optimize`

## Persona Red Flags

**Jordan (Confused First-Timer):** Taps "Enable location", the OS dialog appears, taps Allow — the screen advances with no confirmation that anything was granted. Jordan does not know whether it worked. Then on step 2, having already been asked about notifications back on the terms screen, taps "Turn on notifications" and *nothing happens at all* — no dialog, no message, the screen just closes. Jordan's model of the app is now "the buttons don't do anything." No help link, no explanation of consequences, nothing to click for more.

**Casey (Distracted Mobile User):** One-handed on the street. The primary is bottom-anchored — good. But "Not now" is at the very top-right, requiring a grip shift on the one screen where declining is the fast path. Gets interrupted after step 1 and backgrounds the app; on return, `_step` is widget state, so any process death restarts onboarding at step 1 and re-asks a permission already granted, where the button now does nothing. Never sees a single word about what she gives up by skipping.

**Riley (Stress Tester):** Denies location twice deliberately. Third run: the button is inert, the screen still advances, and the app reports success. Then books a delivery — `LocationService.currentLocation()` returns `null` and the map silently falls back to a default center, so the pickup point is wrong with no error shown anywhere. Riley files this as "app silently books from the wrong address."

**Ama (project-specific: first-time sender in Accra, prepaid data, standing in Makola market):** Bright daylight, so contrast is fine here — that part is handled. But she is on a metered bundle and has just downloaded an app carrying a megabyte of onboarding art she sees once. She taps "Not now" on notifications because she is in a hurry, and now the app's single most important promise — telling her where her parcel is when the app is closed — is off forever, with nothing in Account to turn it back on. She experiences this as "the app doesn't tell me anything."

## Minor Observations

- **The two titles use different grammar.** "Turn on location" is an instruction; "Stay in the loop" is a benefit — and it's the one line on the screen that doesn't say what the button does. Idiom also cuts against PRODUCT.md's mixed-literacy goal. "Know where your package is" does the same work literally.
- **"Enable location" vs "Turn on notifications"** on consecutive screens, for the same act. Pick one verb.
- **The title block changes height between steps**, so the illustration and the button jump. Step 1's h1 carries a hard-`\n` greeting (`_titleFor`, line 80); step 2 has none. With a long first name at large system font sizes, step 1's h1 can run four lines while step 2 runs one.
- **The greeting and the instruction get identical type treatment** — both 27/800 ink in one `Text`. Two different jobs at one weight, in a system whose own rule is that hierarchy is carried by weight and size. The greeting wants to be `body` or `titleM` above the h1, not part of it.
- **The step change is a hard cut.** `setState(() => _step++)` swaps image, title, body and label between frames, on a screen belonging to a brand whose stated personality is "in motion" and whose register reference names shared-axis as the pattern for exactly this. One 200 ms shared-axis X transition (with the `disableAnimationsOf` fallback `PrimaryButton` already models) would cover it.
- **Padding is hardcoded to 26** while `terms_consent_screen.dart` next door caps its column at 560 with a responsive `_gutter()`. On a tablet this screen's body copy runs the full width, well past the 65-75ch ceiling, and the two consecutive onboarding screens visibly disagree about their measure.
- **The illustrations have no semantics treatment** — no `semanticLabel`, no `excludeFromSemantics: true`. They're decorative; say so explicitly. Also no `errorBuilder`, so a decode failure leaves a broken-image box in the hero slot.
- **`_titleFor` reads the name with `ref.read` inside `build`** — it works because the name is set one screen earlier, but a `watch` is what belongs in `build`.
- **The progress bar counts permission steps, not onboarding steps.** The user has already passed terms and name; the bar starts over at "1 of 2" and implies the flow is half done at step 1 of 4.

## Questions to Consider

- What if this screen showed the *result*? A segment turning green, the title becoming "Location is on" — the app's own design language already has a vocabulary for live/active state, and this screen uses none of it.
- Does this need to be two full screens? Both asks are one sentence each. What would a single screen with two rows — each with its own status and its own button — cost, and would it be more honest about what has and hasn't been granted?
- What does the app do the first time it actually needs location and doesn't have it? Right now: silently centers the map somewhere else. If that moment were designed, would this screen still need to carry all the weight?
- If a user says "Not now" to both, what is the app's plan? There currently isn't one. What should it be?
