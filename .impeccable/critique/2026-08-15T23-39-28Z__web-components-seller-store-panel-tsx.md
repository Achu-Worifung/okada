---
target: "the seller store page (/seller#store)"
total_score: 24
p0_count: 0
p1_count: 3
timestamp: 2026-08-15T23-39-28Z
slug: web-components-seller-store-panel-tsx
---
⚠️ DEGRADED: single-context (harness policy forbids spawning sub-agents unless the user asks; Assessment A ran first, detector + browser evidence after)

**Target**: `/seller#store` → `web/components/seller/store-panel.tsx`, plus `opening-hours-editor.tsx` (new since the last critique), `image-upload-field.tsx`, `location-field.tsx`, `components/developers/ui.tsx`, `console.tsx`.
**Evidence**: full source read; live run at `localhost:3000/seller#store` against the running API (`:8000`) with a throwaway verified seller walked through six states — set-up-but-closed → open → hours written but unsaved → overnight window saved → schedule enabled → auto-closed; computed-contrast sweep of every text node in the panel; heading-structure and tap-target measurement in-page; `detect.mjs` CLI scan; backend `hours.py` / `schemas.py` read to check the UI's claims against what the server actually does. Test seller and store deleted afterwards.
**Not measured this run**: viewport emulation — the browser window would not resize below the desktop width, so narrow-screen behaviour was read from the breakpoints in source rather than measured. The last run measured it at 390px.

#### Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 2 | One store state, four contradictory readouts on one screen; the top block never says when the schedule next opens it; the hours draft restores in silence |
| 2 | Match System / Real World | 3 | "You're open" and "Open" mean two different things; 12-hour inputs sit under 24-hour prose in a market that writes 24-hour |
| 3 | User Control and Freedom | 3 | Undo, drafts and a close-confirmation all shipped — but the hours draft has no discard, and a rejected row survives a tab switch invisibly |
| 4 | Consistency and Standards | 2 | Three commit models on one screen; two drafts with two restore behaviours; unsaved edits block opening in one form and not the other |
| 5 | Error Prevention | 2 | You can open the store with unsaved hours, and save a full week with the schedule switched off — both report success |
| 6 | Recognition Rather Than Recall | 3 | The checklist is a real win; the seller still has to remember that the master switch 800px away is off while filling in seven rows |
| 7 | Flexibility and Efficiency | 1 | No copy-to-all-days, no presets, no bulk anything: a Mon–Sat week is ~18 interactions, one row at a time |
| 8 | Aesthetic and Minimalist Design | 3 | Clean, on-token, zero measured contrast failures, heading structure now correct; seven identical "Closed" rows and a 110ch helper paragraph cost the fourth point |
| 9 | Error Recovery | 3 | Inline `role="alert"`, plain language, work preserved. The one blocking error offers no path to what the seller was trying to say |
| 10 | Help and Documentation | 2 | Better hints throughout, but nothing explains what "Follow these hours" does, what a pause does to orders in flight, or how to say "never closed" — and one disabled control explains itself only in a `title` |
| **Total** | | **24/40** | **Acceptable — the old wounds are closed and the new section reopened them one floor down** |

#### Anti-Patterns Verdict

**Does this look AI-generated? No.** Nothing here trips the shared bans: no gradient text, no glassmorphism, no side-stripe borders, no hero-metric block, no identical card grid, no second font family, no second shadow, no uppercase-tracked or numbered eyebrows. Every radius, colour and space resolves to a `globals.css` token that mirrors DESIGN.md.

Against the **product** slop test — would someone fluent in Stripe or Linear trust this? — the craft says yes and the state model says not yet. Nothing is *strange*; things are *inconsistent*. The panel above and the section below were designed by the same hand to two different specs.

**Deterministic scan**: `detect.mjs` returned **0 findings** (exit 0) across `store-panel.tsx`, `opening-hours-editor.tsx`, `image-upload-field.tsx` and `ui.tsx`. A computed-contrast sweep of every text node in the live panel against its resolved background found **zero** AA failures at either size threshold — including the muted "Closed" labels, the placeholder text and the disabled Pause control. Heading structure is now `h1 → four h2s`, one per `<section aria-labelledby>`: the flat-hierarchy finding from the last run is genuinely fixed.

**Visual overlays**: none, and deliberately — the CLI scan found nothing to overlay. Evidence came instead from six live state walkthroughs, a contrast sweep, a tap-target measurement and a heading audit. Read "no overlay" as "nothing to highlight", not as a skipped step.

#### Overall Impression

Every P1 from the 14 August critique is fixed, and fixed properly rather than patched. `blockers` is now the single source of truth the doc comment promises; the notice and the button read off the same list and can no longer contradict each other. The form is a `sessionStorage` draft with an explicit restore notice and a discard escape. `Close store` asks first, and says what it does to orders already placed. Uploads can be removed. Sections are real headings. That is six of the last report's ten complaints, closed.

Then Opening Hours landed underneath, and it is a second state machine that does not know the first one exists. The panel's own doc comment argues that deriving "can I open?" in two places is what produced the last bug — and the new section derives its own dirty state, keeps its own draft, has its own Save, and is invisible to `blockers`. So the same class of defect is back, one section lower.

The single biggest opportunity is to make the whole panel answer one question in one voice: *can a customer order from me right now, and if not, when?* Today four elements answer it and three of them disagree.

#### What's Working

- **The checklist earned its place.** Three preconditions, all visible at once, ticked or numbered, each with a plain sentence saying why it matters ("Where a rider collects every order you take"). I watched it collapse into a single trading line the moment the last box was ticked. This is the fix the last critique asked for and it is better than what was asked for.
- **The drafts are real.** I filled in a week of hours, switched to Orders, came back, and every row was still there. On a phone, outdoors, with the order queue one tab away by design, that is the difference between a feature and a chore. The store form goes further and *tells* you it restored, with a Discard button.
- **Busy, disabled and inert are three different things, everywhere.** `Button` keeps the fill and the glow while working, drops to a flat muted fill when there is no action behind it, and the "nothing to save" state is not a dead button at all but a check glyph and the words "All changes saved". That distinction is held consistently across both forms and the uploader.

#### Priority Issues

**[P1] Four elements on one screen disagree about whether the store is open**

Set a schedule, enable it, and look at the top of the panel outside those hours. The header chip says **Closed** (grey). The section heading says **Open for orders**. The body says **"You're open — your opening hours have you shut at the moment."** And the block wearing all of it is filled with **Signal Tint** — the green that DESIGN.md reserves for *go / active / live*. I captured this state live.

The cause is two definitions of one word. `store-panel.tsx:293` keys the tint to `store.is_open` (the master switch); `console.tsx:316` keys the chip to `store.is_open_now` (the switch narrowed by hours and pauses). Both are labelled "open" to the seller.

**Why it matters**: this is the only question the panel exists to answer, and the screen gives four answers. The green one is wrong in the way that costs money — a seller glancing at a green block assumes orders are coming in. It is also a One Green Rule violation on the panel that defines the rule's stakes.

**Fix**: paint the tint from `is_open_now`, not `is_open`. Give the two states different words — the switch is "taking orders" / "not taking orders", the moment is "open now" / "closed now" — and never print "open" bare. And put `opens_next` in the top block: the block currently withholds the one fact that resolves the contradiction, while the section below it already renders it fine.
**Suggested command**: `/impeccable clarify`

**[P1] "Open for orders" ignores unsaved opening hours**

I filled in Monday's hours, left them unsaved, scrolled up, and the green `Open for orders` button was live and unqualified. I pressed it. The store went live 24/7 with an empty schedule while a week of hours sat unsaved two screens below.

`blockers` (`store-panel.tsx:192-199`) unshifts `"save your changes first"` for the profile form's dirty state, with a comment explaining exactly why: *"opening publishes what the server has, so going live with edits still in the form would put the old address in front of customers."* The identical argument applies to hours, and the hours editor's dirty state is a `useState` inside a child the parent cannot see.

**Why it matters**: it is the last action in the setup flow, taken at the moment of maximum confidence, and it silently discards the work the seller thinks they are activating. A store trading overnight that nobody is there to cook for is the exact failure the hours feature was built to prevent.

**Fix**: lift the hours' dirty flag to the panel (a callback, or move both drafts into one hook) and feed it into `blockers`. One list, one button, one truth — which is what the panel's doc comment already claims.
**Suggested command**: `/impeccable harden`

**[P1] A full week of hours saves successfully while the schedule is switched off**

"Follow these hours" is unchecked by default and sits at the far-right margin of the section header, ~800px from the rows it governs. Nothing in the seven day-rows changes when it is off — no dimming, no note, no difference at all. I filled in a week with it off, pressed Save hours, and got a green success notice reading: **"Saved. You're back to opening and closing by hand."**

**Why it matters**: it is a success message for the opposite of what the seller just did, phrased as if they had reverted something they never enabled. Meanwhile `save()` validates the mirror case (schedule on, no hours) with a good, specific error — so the guard exists and points only one way. A seller can leave this screen believing the store opens at 09:00 tomorrow when nothing will happen at all.

**Fix**: make the switch's state visible in the rows it controls, not just at the header — the whole grid should read as inert when the schedule isn't in force. Then either warn on save ("Saved — but your store won't follow these until you switch on *Follow these hours*") or, better, treat writing hours as intent and offer to switch it on in the same breath.
**Suggested command**: `/impeccable clarify`

**[P2] Setting a normal week is eighteen interactions, one row at a time**

Every day is ticked individually and every time typed individually. Mon–Sat, 09:00–17:00 is 6 checkboxes and 12 time edits, on a phone, with no copy-to-all-days, no "same every day", no presets and no keyboard path. The first-run state is seven identical rows reading "Closed", which teaches nothing about what the section is for.

**Why it matters**: this is the one screen in the console with a genuinely repetitive data-entry task, and it has none of the accelerators the category has had since Google Business Profile. It is also the screen most likely to be abandoned halfway — which the draft now rescues, but rescuing a chore is not the same as removing it.

**Fix**: a "Copy Monday to every day" action once one day has times in it, and a first-run empty state offering a real starting point ("Most stores: Mon–Sat, 09:00–17:00 — start there") instead of seven blank rows.
**Suggested command**: `/impeccable onboard`

**[P2] "Open 24 hours" cannot be expressed, and the error says to delete the row**

A pharmacy or a fuel-stop that never closes has no way to say so. `<input type="time">` cannot produce `24:00`, so the seller's only move is `00:00` → `00:00`, which the client rejects with: *"One of your times starts and ends at the same moment. Give it an end, or take the row out."* The backend's own validator for the identical case says something better — *use 00:00 to 24:00 for a day you never close* — and the UI makes that string unreachable.

The neighbouring case is nearly as rough: type Monday 18:00 → 02:00 and the row silently becomes **Monday 06:00 PM – 12:00 AM** plus a new **Tuesday 12:00 AM – 02:00 AM** you never ticked. The backend split is correct (`hours.py:106-147`) and the behaviour is explained — in a 110-character paragraph *below* the seven rows, which the seller reads after the rewrite, not before. And "6:00 PM to 12:00 AM" reads to most people as a window running backwards through the day.

**Why it matters**: two of the most ordinary real-world schedules in Accra — the all-night provisions shop and the chop bar that runs past midnight — are the two the editor handles worst.

**Fix**: an "Open all day" control per row that writes `00:00–24:00` directly, since the native input can't. Render a `24:00` close as "midnight" rather than "12:00 AM". And move the overnight explanation to where the split happens: a notice after the save that says what was rewritten and why, not a paragraph hoping to be read first.
**Suggested command**: `/impeccable clarify`

#### Persona Red Flags

**Alex (Power User)**: Ticks Monday, types the times, then discovers there is no way to apply them to Tuesday — eighteen interactions for a shape the interface could have offered in one. No keyboard shortcut anywhere on the panel; no Cmd+S on either form; the two Saves are in two different places and neither is reachable without scrolling. Hits Save hours, gets "Saved. You're back to opening and closing by hand", and has to go hunting for what he apparently just turned off.

**Sam (Screen reader / keyboard)**: The `Pause until next opening` control is disabled with its only explanation in a `title` attribute — invisible to a screen reader on most pairings, unreachable by keyboard (disabled buttons take no focus), and invisible on touch entirely. Verified live: `disabled: true`, `title: "Switch on your hours first…"`, and no `aria-describedby`. The seven day toggles measure 160×29px and the master "Follow these hours" toggle 145×**21px** — under the 24×24 WCAG 2.5.8 floor and well under the 44px floor PRODUCT.md sets for this product. On the plus side, every time input carries a distinct `aria-label` ("Monday opens"), the heading structure is correct, and the contrast sweep came back with zero failures.

**Riley (Stress tester)**: Types 18:00→02:00, gets two rows on two days with no explanation attached to the event. Types 00:00→00:00 and is told to delete the row. Leaves an invalid row on screen, switches to Orders and back — the row is restored silently, the error message is gone, and nothing marks the section as holding something that will not save. The store-details form directly above handles the same situation with a notice and a Discard button; the hours editor does neither.

**Akos (Accra food seller, phone-only, PRODUCT.md's actual user)**: Fills in her week standing in the market with one thumb, presses Save hours, reads "Saved. You're back to opening and closing by hand", and does not know whether her store will open tomorrow. Scrolls up to the block that says "You're open" while the header says "Closed". Wants to say "I've sold out, back tomorrow" and finds the control for it — `Pause until next opening` — three sections below the block she is reading, greyed out, with no visible reason. The one place that explains the pause is a tooltip her phone cannot show her.

#### Minor Observations

- The `className="h-9 px-2"` on the "Another time" button never applies — `h-12` from `QuietButton`'s base wins in the compiled stylesheet, so both render at 48px. Harmless (48px is the better number) but the stated intent is dead code.
- The helper paragraph under the day grid runs ~110 characters per line at desktop width, against the 65–75ch guidance. It is also the longest single block of prose on the panel and the one most likely to be skipped.
- `TradingLine`'s closed-but-set-up copy ("You're set up. Open whenever you're ready to take orders.") sits under an `h2` reading **"Open for orders"** — the heading reads as a status claim for a store that is closed. `remaining.length > 0 ? "Before you open" : "Open for orders"` needs a third branch.
- Mixed clock notation: `<input type="time">` renders 12-hour under an en-US locale, while every explanatory string on the panel writes 24-hour ("18:00 to 02:00"). Ghana writes 24-hour; the inputs follow the browser.
- `whenLabel` correctly pins to UTC and explains why in a comment — a genuinely good decision that would have shipped a bug in either direction without it.
- The empty hours state offers no way to see what the schedule *does*: nothing previews "so customers can order Mon 18:00–02:00" back to the seller in their own words before they commit.

#### Questions to Consider

- What if there were only one Save on this panel? Three commit models — form save, hours save, instant image upload — is three things to learn about one screen. What is actually gained by the second form?
- What if writing opening hours simply *meant* following them, and the escape hatch were "ignore my hours for now" rather than an unchecked box the seller has to find first?
- The top block is the panel's answer to "am I trading?" — why does it withhold `opens_next`, the answer to the seller's very next question, when the section below it already renders that string?
- Is "open" one concept or two? Everything on this screen that contradicts itself contradicts itself on that word.
