---
target: "the /seller#store panel"
total_score: 23
p0_count: 0
p1_count: 3
timestamp: 2026-08-14T02-29-15Z
slug: web-components-seller-store-panel-tsx
---
⚠️ DEGRADED: single-context (harness policy forbids spawning sub-agents unless the user asks; Assessment A ran first, B after)

**Target**: `/seller#store` → `web/components/seller/store-panel.tsx`, on `location-field.tsx`, `image-upload-field.tsx`, `components/developers/ui.tsx`, `components/app-shell.tsx`
**Evidence**: source read in full; live run at `localhost:3000/seller#store` against the running API (`:8000`) with a real throwaway store walked through all four states — first-run (not deliverable, email unverified) → location picked → saved → email verified → open; computed-contrast sweep of every text node in the panel; accessibility-tree and heading-structure read in-page; tap-target measurement and layout probe at 390px; `detect.mjs` CLI scan. Test seller and store deleted afterwards.

#### Design Health Score

| # | Heuristic | Score | Key Issue |
|---|-----------|-------|-----------|
| 1 | Visibility of System Status | 3 | Success notice contradicts the button beside it; image upload confirms nothing; no unsaved-changes indicator beyond a button label |
| 2 | Match System / Real World | 3 | "open when you're ready to **cook**" ships to pharmacies, electronics and fashion stores |
| 3 | User Control and Freedom | 1 | Unsaved edits are silently destroyed on tab switch or refresh; no undo; an uploaded logo/banner can never be removed |
| 4 | Consistency and Standards | 2 | Two commit models on one screen (form-save vs instant upload), unmarked; "Pickup location" is a `<label>` in one state and a `<p>` in the other; `Close store` isn't gated by `dirty` while `Open for orders` is |
| 5 | Error Prevention | 2 | Turning the business publicly on/off takes one click with no confirmation; `Close store` silently discards unsaved edits; no client-side image validation |
| 6 | Recognition Rather Than Recall | 3 | The blockers to opening are revealed one at a time, so the seller has to remember what's left |
| 7 | Flexibility and Efficiency | 2 | No autosave, no draft recovery, no image removal, no character counters on 120/2000-char fields |
| 8 | Aesthetic and Minimalist Design | 3 | Genuinely clean and on-token; loses points for a flat hierarchy (section header styled identically to field labels), a marooned right-aligned status line, and the same sentence printed three times in the open state |
| 9 | Error Recovery | 3 | Inline `role="alert"` notices, plain language, form preserved — solid. No retry affordance on a failed save |
| 10 | Help and Documentation | 1 | Zero contextual help on this panel: nothing says what closing does to orders in flight, what the banner is for or what size it should be, or why the email gate exists |
| **Total** | | **23/40** | **Acceptable — the craft is well ahead of the state design** |

#### Anti-Patterns Verdict

**Does this look AI-generated? No.** Nothing on this panel trips the shared bans: no gradient text, no glassmorphism, no side-stripe borders, no hero-metric block, no identical card grid, no second font family, no second shadow, no numbered or uppercase-tracked eyebrows. Radii, spacing and colour all resolve to `globals.css` tokens that mirror DESIGN.md. The location picker is a genuinely considered component, not a generated one — the debounce sequencing, the `mousedown`-beats-`blur` fix and the "landmark beats a street name" hint are all things a template doesn't produce.

Against the **product** slop test — *would someone fluent in Stripe or Linear trust this?* — the answer is mostly yes, and the exception is not strangeness but **state fidelity**. The screen renders four different situations with one static layout, and in two of them it says things that aren't true.

**Deterministic scan**: `detect.mjs` returned **0 findings** (exit 0) across `store-panel.tsx`, `location-field.tsx`, `image-upload-field.tsx` and `console.tsx`. A computed-contrast sweep of every text node in `#console-tabpanel` against its resolved background found **zero** AA failures at either size threshold, including the disabled-button labels and the placeholder text — the ink ramp's "verified against soft, not just white" discipline is holding. The one measured target failure is `Check it on a map` at **106×17px** on a phone (PRODUCT.md's own floor is 44px; WCAG 2.5.8 AA is 24px).

**Visual overlays**: none, and deliberately. The CLI scan found nothing to overlay, so injecting `detect.js` would have highlighted an empty set. Browser evidence came instead from four live state walkthroughs, a heading/label audit, a contrast sweep and a 390px layout probe. Read "no overlay" as "nothing to highlight", not as a skipped step.

#### Overall Impression

This panel knows exactly what it is for. The doc comment says the goal is "open for orders", not "save changes", and the button priority genuinely swaps to prove it — that's a real design decision, executed. The location field is the best component in the seller console and it fixed a bug that was dispatching riders to the Baltic.

What's missing is that the panel treats "open for orders" as a **button** rather than as a **state the seller is trying to reach**. There are three preconditions (name, pickup location, confirmed email), they live in three different places, and the screen only ever shows you the one you're currently failing. The single biggest opportunity is to stop hiding the finish line: put the whole path to open in one visible, ordered block, and let the panel below be the form that fills it in.

#### What's Working

- **The button-priority swap.** `Save changes` is the green hero while there's something to save; the moment there isn't, it demotes itself to an outline and `Open for orders` takes the glow. I watched it happen live and it reads perfectly — the one green thing on screen is always the thing that actually moves you forward. That's the One Green Rule doing real work, not decoration.
- **The location field.** Search with debounce and stale-response guarding, a GPS path that asks for a landmark instead of a street name, an outside-Ghana sanity check that questions rather than blocks, and a confirmed state that shows the pin as a read-only row with a link out to a map. Replacing two lat/lng inputs with this is the single largest UX win in the console.
- **Error and busy discipline.** Errors are inline `role="alert"` Notices in plain language that never wipe the form; busy keeps the fill and adds a spinner rather than swapping the label. The primitives in `ui.tsx` are better thought through than most design systems' equivalents.

#### Priority Issues

**[P1] The panel congratulates you and refuses you in the same breath**
Save the pickup location on an unverified account and the screen reads, verbatim and simultaneously: a green *"Saved. You can open for orders now."* — and, 700px to its right, a disabled button with *"Confirm your email to open."* I captured this live. The cause is `store-panel.tsx:114-118`, where the success copy tests only `updated.is_deliverable && !store.is_deliverable` while the button at line 217 also tests `!emailVerified`.
**Why it matters**: this is the highest-stakes sentence on the screen, at the emotional peak of setup, and it's false. A first-time seller in Accra reads "you can open now", reaches for the button, and finds it dead. That is exactly the moment trust in the tool is set.
**Fix**: derive both the copy and the button state from one function that returns the *remaining* blockers. If any remain, the notice says what's left ("Saved. Confirm your email and you can open."), never "you can open now".
**Suggested command**: `/impeccable clarify`

**[P1] Unsaved edits are destroyed silently, with no warning and no recovery**
I typed a description, tapped `Orders` in the bottom nav, tapped `Store` again, and the field came back **empty**. `console.tsx:377` unmounts `StorePanel` on every tab change and all its state is local `useState`. The same loss happens on refresh, and it takes a picked-but-unsaved pickup location with it. `Close store` isn't disabled by `dirty` either, so closing the shop also throws away whatever was typed — while showing a cheerful "You're closed" confirmation that implies everything landed.
**Why it matters**: this audience is one-handed, outdoors, on intermittent data, and interrupted constantly — PRODUCT.md says so explicitly. The bottom nav puts `Orders` one thumb-width from the field they're typing into, and a seller *should* check a new order mid-sentence. Losing their work for it is the app punishing correct behaviour.
**Fix**: lift the draft to the console (or a `sessionStorage` draft keyed to the store) so the panel remounts into what they typed, and gate the tab switch on a dirty form — either autosave or a "You have unsaved changes" confirm. At minimum, disable `Close store` while dirty, the way `Open for orders` already is.
**Suggested command**: `/impeccable harden`

**[P1] The path to "open" is a staircase of one-at-a-time surprises**
Three things gate opening — a name, a saved pickup location, a confirmed email — and the panel only ever names the one blocking you *right now*, in 13px muted type, right-aligned roughly 660px away from the button it explains. Fix one, discover the next. The top notice compounds it by claiming *"One thing left"* when two remain. And the disabled button carries no `aria-describedby`, so a screen-reader user gets "Open for orders, dimmed" and no reason at all.
**Why it matters**: the seller can't tell how far from trading they are, can't plan, and can't tell whether they're two minutes or two days out. It also makes the email gate feel arbitrary rather than like step 3 of 3.
**Fix**: one ordered checklist near the top, all three items always visible, each showing done or not-yet with the action beside it. Then the hint text under the button can go away entirely, and `aria-describedby` on the disabled button points at the first unmet item.
**Suggested command**: `/impeccable onboard`

**[P2] "Store images" is a second, unannounced way to change your store**
Everything above the divider is a form you edit and then save. Everything below it commits the instant you pick a file, with no confirmation that it worked, no way to remove an image once uploaded (only "Replace"), no size or dimension guidance, and a `None` box that teaches nothing about what a banner is or where customers will see it. Semantically it's worse: `Logo` and `Banner` are `<label>` elements with no `htmlFor` and no wrapped control — dangling labels — so a screen reader finds **two identically-named "Upload" buttons** with nothing to tell them apart.
**Why it matters**: two commit models on one screen with no marker means the seller learns the wrong rule from whichever half they touch first. And the banner is the top of their public storefront — the one image that decides whether a customer scrolls — presented here as an empty grey rectangle labelled "None".
**Fix**: name the buttons for what they upload ("Upload logo" / "Upload banner", or `aria-label`), make the labels real `<label htmlFor>` or drop them for a proper `<h3>`, add a Remove action, state the target dimensions in the hint, and confirm the upload with a Notice like every other action on the page.
**Suggested command**: `/impeccable harden`

**[P2] Everything on the panel is the same typographic rank**
`Store images` (a section) and `Logo` (a field inside it) are both `text-small font-bold text-ink`. So are `Store name`, `Description`, `Category` and `Pickup location`. The entire panel contains exactly **one** heading element — the store name in the top bar — so heading navigation is useless, and visually there's no altitude difference between "here is a group of things" and "here is one thing". On a 1024px column the short fields also run the full 836px, so a 20-character store name sits in a field wide enough for a paragraph.
**Why it matters**: with no rank, the seller scans the panel as one undifferentiated list of seven equal items instead of three groups, and the section that isn't part of the save-flow doesn't announce itself as separate.
**Fix**: make the two section markers real `<h2>`s a step up in size, keep field labels where they are, and cap short inputs (name, category) at a sane measure instead of full-bleed.
**Suggested command**: `/impeccable typeset`

#### Persona Red Flags

**Sam (Accessibility-Dependent)**: Heading navigation returns exactly one heading for the whole page — no way to jump to the image section. `Open for orders` is announced as "dimmed" with no reason attached; the explanation exists as unassociated text far to the right. Two buttons both announce as "Upload" with no distinguishing context, because `Logo` and `Banner` are orphan `<label>`s. `Saved` is announced as a dimmed button, so it's unclear whether it's a state or an action that failed. On the plus side: contrast passes everywhere at both thresholds, the combobox is correctly wired (`aria-expanded`, `aria-activedescendant`, roving option ids), focus rings are visible, and errors are `role="alert"`.

**Casey (Distracted Mobile)**: Types half a description, taps `Orders` to check a ping that just came in, taps back — the description is gone, with no warning before and no notice after. Refreshing does the same. `Check it on a map` — the one way to confirm riders will be sent to the right place — is a 17px-tall inline link, roughly a third of a thumb. Five tabs share a 390px bottom bar at 75px each, so labels like "Overview" run edge to edge at 12px. The action row that decides whether the store is trading sits mid-page rather than in the thumb zone.

**Adjoa (project-specific: market seller in Accra, first phone dashboard, mixed literacy — from PRODUCT.md)**: Reads "Saved. You can open for orders now.", taps the button, nothing happens — and she has no reason to connect that to an email she hasn't opened yet. Sells fabric, and the app tells her to open "when you're ready to **cook**" (5 of the 7 store categories aren't food). Uploads a banner, sees no confirmation, uploads it twice to be sure. Wants the wrong photo gone and finds no way to remove it. Nothing anywhere tells her what happens to orders already placed if she taps `Close store` — the copy explains it *after* she taps, in the confirmation.

#### Minor Observations

- `Saved` is a permanently inert 48px button occupying the primary slot. It's a status word wearing a button's clothes; when there's nothing to save it should stop being a control.
- In the open state the same sentence — "Customers can order from you now" — is printed twice within one screen (success Notice and right-aligned hint), while the header chip says "Open" a third time.
- `Pickup location` is a `<label htmlFor>` while editing and a plain `<p>` once confirmed. Same field, two different semantics depending on state.
- The suggestion list clips the fifth result mid-row (`max-h-72` plus `py-1`). It does signal scrollability, but the half-row reads as a rendering slip.
- `maxLength` 120 and 2000 on name and description with no counter — the input just stops accepting characters.
- Changing the pickup location while the store is open and orders are in flight draws no warning at all.
- Category defaults to `Uncategorised` and the hint says a category "helps customers find you", but nothing ever nudges the seller to pick one.
- Going live — the moment a seller's business starts trading — is marked by a chip flip and a small green notice, with no motion. For a brand whose stated principles are "speed you can feel" and "live status is the hero", this is the one peak moment on the panel and it's the flattest thing on it.

#### Questions to Consider

- What if the top of this panel were the checklist to open, and the form below it were just the means — instead of a form with the goal hidden in a 13px line at the far right?
- If the seller never taps `Save changes`, what should happen to what they typed? Right now the answer is "it's deleted", and nobody decided that.
- Is `Close store` really the quietest control in the system? It's the switch that stops a business from taking money.
- What would this screen look like if it opened knowing whether this is day one or day two hundred?
