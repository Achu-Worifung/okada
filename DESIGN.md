---
name: OkadaDrop
description: Fast, trustworthy peer-to-peer okada package delivery for Ghana.
colors:
  primary: "#008048"
  primary-tint: "#E7F5EE"
  primary-tint-border: "#CFEADD"
  primary-on-tint: "#45735C"
  on-primary: "#FFFFFF"
  primary-disabled: "#F4F6F5"
  primary-glow: "#47008048"
  ink: "#0A0A0A"
  text-secondary: "#686F7C"
  text-slate: "#5D6470"
  text-muted: "#6A6F7B"
  surface: "#FFFFFF"
  bg-soft: "#F4F6F5"
  bg-softer: "#F2F4F3"
  border: "#E6E8EB"
  divider: "#F0F1F3"
  danger: "#D03430"
  danger-tint: "#14D03430"
  on-danger: "#FFFFFF"
  map-base: "#E9EFEA"
  map-block: "#DFE8E0"
  map-park: "#CFE3D2"
typography:
  display:
    fontFamily: "Hanken Grotesk, system-ui, sans-serif"
    fontSize: "30px"
    fontWeight: 800
    lineHeight: 1.14
    letterSpacing: "-0.6px"
  headline:
    fontFamily: "Hanken Grotesk, system-ui, sans-serif"
    fontSize: "27px"
    fontWeight: 800
    lineHeight: 1.18
    letterSpacing: "-0.5px"
  title:
    fontFamily: "Hanken Grotesk, system-ui, sans-serif"
    fontSize: "21px"
    fontWeight: 800
    lineHeight: 1.2
    letterSpacing: "-0.4px"
  body:
    fontFamily: "Hanken Grotesk, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 500
    lineHeight: 1.5
    letterSpacing: "normal"
  label:
    fontFamily: "Hanken Grotesk, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "normal"
rounded:
  field: "14px"
  button: "16px"
  card: "18px"
  sheet: "26px"
  pill: "999px"
spacing:
  xs: "6px"
  sm: "10px"
  md: "14px"
  lg: "18px"
  xl: "24px"
  xxl: "32px"
  screen: "22px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.surface}"
    rounded: "{rounded.button}"
    padding: "0 20px"
    height: "56px"
  input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.field}"
    padding: "0 16px"
    height: "58px"
  input-focus:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.field}"
  card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "16px"
  card-selected:
    backgroundColor: "{colors.primary-tint}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "16px"
  status-sheet:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sheet}"
    padding: "24px 22px"
---

# Design System: OkadaDrop

## 1. Overview

**Creative North Star: "The Trusted Courier"**

OkadaDrop carries someone's parcel across Accra on the back of a motorbike, and the
interface has exactly one job: make that feel fast *and* safe. "The Trusted
Courier" is a courier you'd hand your documents to without a second thought —
quick on their feet, but calm, legible, and accountable at every step. The
system is fast-but-reassuring: momentum in the flows, confidence in the surfaces.
Speed shows up as directness (few steps, instant feedback), never as noise.

Visually this is a **clean, flat, high-clarity** system on a white canvas.
Depth is drawn with hairline borders and soft off-white fills, not shadows —
the entire app casts exactly one shadow, the green glow beneath the primary
button, and that scarcity is what makes it read as *the* thing to tap. Colour is
disciplined: near-black text, quiet neutrals, and a single vivid **Signal
Green** that means "go / active / on its way." Type is one confident family
(Hanken Grotesk) run from heavy display weights down to calm body, so hierarchy
comes from weight and size, not from decoration.

This system explicitly rejects the four things OkadaDrop must never be: the **generic
ride-hail clone** (no black-and-yellow, no anonymous map-with-a-pin identity),
the **crypto/fintech flash** (no dark neon gradients, no glassmorphism, no
gradient text), the **cold enterprise dashboard** (no sterile blue-gray SaaS
chrome), and the **cluttered classifieds** look (no cramped, ad-heavy, low-trust
density). White space here is a trust signal, not a luxury.

**Key Characteristics:**
- Flat white canvas; depth from borders + tonal fills, not elevation.
- One saturated accent (Signal Green) carrying "go / live / active."
- Single type family, hierarchy by weight (800 → 500).
- Generous radii (14–26px) and one signature green button glow.
- Built for daylight legibility and intermittent data: high contrast, lean surfaces.

## 2. Colors

A disciplined near-monochrome — white surfaces, graphite text, quiet neutrals —
lit by a single vivid green that is the only color allowed to mean something.

### Primary
- **Signal Green** (`#008048`): The identity color and the only saturated hue in
  the system. Reserved for forward motion — primary buttons, the active nav tab,
  selected states, focused inputs, and live delivery status. When Signal Green
  appears, it means *go, active, on its way*. It is never decoration.

  Deepened from `#00A35C`, which was 3.3:1 against white. This green is
  load-bearing in **both directions** — it fills the primary button under a
  white 16px/700 label, and it *is* small text (the active nav label at 12px,
  inline action labels). Those are the same ratio, so one value settles both;
  at `#008048` it clears 4.5:1 on white and on the soft fills. The deeper green
  reads as more grounded than the old one, which suits a service you're trusting
  with your parcel.
- **Signal Tint** (`#E7F5EE`): The pale green wash behind selected cards, active
  status chips, and highlighted rows. Signals "this one is chosen/live" without
  the weight of full green.
- **Tint Border** (`#CFEADD`): The hairline that outlines a Signal-Tint surface,
  keeping selected cards crisp against white.
- **Tint Ink** (`#45735C`): Deep green for text and glyphs sitting *on* Signal
  Tint — never gray-on-green, always a darker shade of the tint's own hue.
  Tuned to clear WCAG AA (~4.8:1) even at caption size on the tint.

### Neutral
- **Ink** (`#0A0A0A`): Near-black. Headings, primary labels, numbers. The
  workhorse text color; carries almost all hierarchy weight.
- **Secondary Text** (`#686F7C`): Body copy and supporting text (~4.6:1 on the
  softest fill, AA).
- **Slate** (`#5D6470`): Glyphs and icons inside neutral chips/tiles (~5.4:1).
- **Muted** (`#6A6F7B`): Captions, placeholders, hint text (~4.6:1, AA). The
  quietest gray that still clears AA — at the daylight-legibility floor, muted
  and secondary converge; hierarchy is carried by weight and size, never by a
  gray light enough to fail contrast.

  All three are tuned against **Soft / Softer**, not just white. A gray verified
  only on `#FFFFFF` drifts under AA by the time it lands on an inset panel or an
  icon chip, which is where captions actually live.
- **Surface** (`#FFFFFF`): The canvas. Screen background and card fill.
- **Soft** (`#F4F6F5`) / **Softer** (`#F2F4F3`): Off-white fills for icon chips,
  inset panels, and quiet inputs. This is how the system layers *without* shadow.
- **Border** (`#E6E8EB`): The default hairline (1.5px) around inputs and cards.
- **Divider** (`#F0F1F3`): Even quieter — row separators and the nav top edge.

### Semantic
- **Danger** (`#D03430`) / **Danger Tint** (`#14D03430`, ~8%): The one non-green
  accent, scoped strictly to destructive and failure states — delete/cancel
  actions, the offline/cancelled tracking states, and payment-error banners.
  Never decorative; if it isn't a destructive action or an error, it isn't red.
  Deepened from `#E53935` (4.2:1) for the same two-way reason as the green: it
  fills the unread badge under 10px white text, and it is itself the text of
  every error message and destructive label, at 12–15px.

### Tertiary (map backdrop only)
- **Map Base / Block / Park** (`#E9EFEA` / `#DFE8E0` / `#CFE3D2`): The stylised
  green-gray tones of the illustrated map surface. Scoped strictly to the map
  backdrop; never borrow them for UI chrome.
- **Dark adds Road / Highway / Water** (`#2B3430` / `#3A423E` / `#0B1310`)
  alongside its own base/block/park. The illustrated map never needed roads or a
  coastline; the *real* one does, because in dark the tiles are drawn from these
  tokens rather than taken from the SDK (see Dark scheme, and
  `core/theme/map_style.dart`). Water sits *below* base so the Gulf reads as a
  hole; roads climb above it, because roads are the map's structure. All of it
  stays in the same green-black family — a blue water tone would be the only
  blue in the app.

### Named Rules
**The One Green Rule.** Signal Green means *go / active / live* and nothing else.
If green appears on a surface that isn't a primary action, a selection, or a live
status, it's wrong — desaturate it to a neutral. Its rarity is what makes it read.

**The Darker-Hue Rule.** Text on a colored fill is never gray. On Signal Tint use
Tint Ink (`#45735C`); a darker shade of the fill's own hue, never a neutral gray
laid over color.

**The On-Fill Rule.** A label on a solid fill takes that fill's own `on-` token
(`on-primary`, `on-danger`) — never a literal `Colors.white`. White is a
property of the light scheme's fills, not of the brand: the dark scheme lifts
both Signal Green and Danger to stay visible on near-black, which drops white on
them to 1.7:1 and 2.8:1. The `on-` token flips to near-black there. Fill and
label are one decision and move together.

### Dark scheme

Dark is a designed counterpart, not an inversion, and it is a first-class scheme
the user can pick (Account → Appearance: System / Light / Dark, persisted).
What changes:

- **Signal Green lifts** to `#3DD98B`; the light `#008048` is only 2.4:1 on near-black.
- **Surfaces climb by tonal step** (`#0E1210` → `#171C1A` → `#1F2523`), which is
  how depth reads here. Borders stay, but subordinate to tone.
- **The glow is dropped** (see Elevation).
- **Text is never a const.** The ramp resolves through the palette, so hierarchy
  colors (ink / secondary / muted) swap with the scheme. This is what the ramp
  exists for; a hardcoded ink is the one way to reintroduce the original bug.
- **The map is styled, not left stock.** The tiles are the one surface Flutter
  doesn't paint, so they don't follow the palette on their own — dark shipped a
  sheet of daylight white under a near-black status sheet, making the brightest
  thing on screen the thing nobody was reading. Dark now draws its own tiles from
  the map tokens: labels take the same ink → secondary → muted ramp as the rest
  of the app, Google's saturated POI glyphs are switched off (they'd be the
  loudest color on a screen where green is supposed to mean *go*), and the route
  line stays the brightest mark on the map. **Light stays on the SDK's own
  tiles** — that's a decision, not a gap: stock light already sits where the
  light app sits, and Google's cartography beats a re-tint of it.

## 3. Typography

**Display / Body / Label Font:** Hanken Grotesk, **bundled with the app**
(`assets/fonts/`, weights 400–800, OFL). Not fetched at runtime: on intermittent
mobile data a failed fetch silently dropped the whole type system to Roboto.

**Character:** One humanist-geometric grotesk doing all the work. Hierarchy comes
from *weight and size*, not from a second typeface — heavy 800 display weights
feel confident and quick to scan, while the 500-weight body stays calm and
readable. Negative tracking on the big weights (down to -0.6px) tightens
headings into decisive blocks without letting letters touch.

### Hierarchy
- **Display** (800, 30px, 1.14, -0.6px): Screen-opening statements — the welcome
  hero, big confirmation moments. One per screen at most.
- **Headline** (800, 27px, 1.18, -0.5px): Primary screen titles ("Where to?",
  "Confirm & pay").
- **Title** (800, 21px / 800, 18px / 700, 17px): Section headers, sheet titles,
  card headings. The 17px/700 "titleM" is the everyday emphasis weight.
- **Body** (500, 16px, 1.5, Secondary Text): Paragraphs, descriptions, helper
  copy. Set in Secondary Text on white, not Ink, so it reads as supporting.
- **Label** (600, 15px): Field values, list titles, buttons-adjacent text.
  **Caption** (500, 13px, Muted) and **Small** (500, 12px, Muted) handle
  metadata, nav labels, and timestamps.

### Named Rules
**The One-Family Rule.** Hanken Grotesk only. Never pair it with a second sans
"for contrast" — contrast lives in the weight jump from 800 to 500. No serif,
no mono, no decorative display face.

**The Weighted-Hierarchy Rule.** Headings are 800 and dark; body is 500 and
secondary-gray. Never make a heading bigger by making it lighter — in this system
importance always moves toward heavier *and* darker.

## 4. Elevation

This is a **flat system**. Depth is built from hairline borders (`#E6E8EB`) and
soft off-white fills (`#F4F6F5` / `#F2F4F3`) layered on a white canvas — never
from ambient drop-shadows. Cards, inputs, sheets, and tiles all sit at rest with
no elevation; separation is a 1.5px border or a tonal fill shift, nothing more.

### Shadow Vocabulary
- **Signal Glow** (`box-shadow: 0 10px 22px rgba(0,163,92,0.28)`): The one shadow
  in the entire system. It lives *only* under the primary green button, tinted
  green rather than black, so the main action feels lifted and tappable. It is a
  brand mark as much as an elevation. **Light scheme only** — on near-black a
  green glow reads as smear, and in dark the button's fill is already the
  brightest thing on screen, so the scarcity argument holds without it.

### Named Rules
**The One-Shadow Rule.** The Signal Glow under the primary button is the only
shadow permitted. Every other surface is flat. If you're reaching for a second
drop-shadow to separate two elements, use a border or a `bg-soft` fill instead —
the answer is never a new shadow.

## 5. Components

Components read **clean & quick**: light, borderless-until-needed, fast to scan.
Weight is spent only on the primary action; everything else stays out of the way.

### Buttons
- **Shape:** Softly rounded (16px radius), 56px tall, full-width by default.
- **Primary:** Signal Green fill, white 16px/700 label, optional trailing arrow,
  and the Signal Glow beneath it. The one heavy, tactile element per screen.
- **States:** Ink-ripple on press. **Busy and disabled are different things.**
  Busy keeps the green fill and the glow — the action is happening — and swaps
  the label for a white spinner. Disabled (no action behind it) drops to a flat
  `bg-soft` fill with a muted label: unmistakably inert, and still readable, so
  the user can see what the button *would* do.

### Cards / Selection Tiles
- **Corner Style:** 18px radius (`radiusCard`); bottom sheets open at 26px top corners.
- **Background:** White at rest; **Signal Tint** (`#E7F5EE`) when selected/active.
- **Border:** 1.5px. Selection controls (package size, schedule, payment) shift
  to a full **Signal Green** (`#008048`) border for unambiguous feedback and pair
  it with a check/radio glyph. The softer **Tint Border** (`#CFEADD`) is reserved
  for the *recommended* role card on welcome — emphasis, not selection.
- **Shadow Strategy:** None. See Elevation — separation is border + fill only.
- **Internal Padding:** 16px. Selection is shown by the tint+border swap, plus a
  green glyph chip, never by a shadow or scale bump.

### Inputs / Fields
- **Style:** White fill, 1.5px `#E6E8EB` border, 14px radius, 58px tall so forms
  line up on a shared baseline.
- **Focus:** Border shifts to Signal Green (`#008048`). No glow, no fill change —
  a single decisive border color says "active."
- **Placeholder:** Muted (`#6A6F7B`) at the field's own weight; never lighter.

### Navigation
- **Bottom nav:** Three tabs (Home / Activity / Account), white bar with a 1px
  `#F0F1F3` top divider, 64px tall, safe-area aware. Outline icons (22px) + 12px
  label. Active tab is Signal Green icon **and** label; inactive is Muted. Status
  is never encoded by color alone — the label weight and icon reinforce it.

### Place / Address Tile (signature)
- A reusable row: a 38px circular `bg-soft` icon chip (slate glyph) + a 15px/600
  title over a 13px caption subtitle. The workhorse of the booking flow — used on
  home, route, and destination search. Flat, tap-to-select, ellipsis-truncated.

### Status Sheet (signature)
- The live-tracking hero: a bottom sheet (26px top corners, white) that surfaces
  the current delivery state. The active step wears Signal Tint + a green glyph;
  completed/pending steps stay neutral. This is where "live status is the hero"
  is earned — state changes must be obvious and animated.

### Status Timeline (signature)
- The progress track inside any "where is it right now" surface: filled green
  dots behind you, a growing connector to the one you're on, hollow border-grey
  dots ahead, and a **checkmark on every completed step** so progress survives
  colour-blindness and daylight. Announced as "Step N of M", never as a row of
  unlabelled shapes. 400ms ease-out on advance, cut to nothing under Remove
  animations.
- It takes a step index and a count, not a status enum, because **it belongs to
  both flows**: deliveries run five steps, marketplace orders run six. It was
  hard-wired to `DeliveryStatus` while the order screen shipped a static
  rectangle, which is the one thing a status surface in this app may not be. If
  a third sequence appears, it uses this — a new progress widget is always
  wrong.

### Quantity Stepper (signature)
- The −/count/+ control for a cart line: Signal Tint fill, full Signal Green
  1.5px border, `radiusField` corners. The **painted chip is compact and the
  touch targets are 48dp** — hit area is not obliged to match paint, and this is
  the highest-frequency control in the app, held one-handed outdoors.
- At a quantity of one the minus becomes a **delete glyph** and its label
  changes with it: "one fewer" and "gone" are different actions and must not
  look identical. The count animates 140ms on change, so the number reads as
  *your tap did that* rather than as a redraw.
- Every glyph carries a name that includes the item ("One more Jollof"). Two
  adjacent unnamed buttons is what a screen reader used to find here, which is
  indistinguishable from noise.

### Map marks (signature)
- Three marks, and **three shapes**, painted from the palette rather than taken
  from the SDK: **origin** is a flat ink ring with a surface core, **destination**
  is an ink pin planted at its tip, **rider** is the green pip — the only mark
  that moves and the only one that is ever green. Colour reinforces the
  difference; shape carries it, so the three survive daylight, colour-blindness,
  and a small screen at arm's length.
- The stock `defaultMarkerWithHue` teardrops are banned twice over: they don't
  move with the scheme, and the red one puts Danger on a drop-off, which is
  neither destructive nor an error. The endpoints take **Ink**, which flips with
  the scheme and so reads on both maps for free.
- Marks are **bitmaps handed to the SDK**, so they repaint only when told: on a
  scheme change *and* on a display-density change. Paint at the device pixel
  ratio — a 1x marker is the blurriest thing on a sharp map, and it's the thing
  the user is looking for.

### Floating map controls
- Exactly one object, used twice: solid **surface** fill, hairline **border**,
  12px radius, 48×48, one soft lift. The tracking screen's close button and the
  map's recenter button are the only controls that ever float over a map, and two
  floating controls that don't match means one of them is wrong.
- The SDK's own recenter button is **off** (`myLocationButtonEnabled: false`) —
  it's a white circle Google draws itself, unstyleable, and the brightest thing
  on the dark map. The blue "my location" dot **stays**: it's the OS's signifier
  for *you are here*, and reinventing it would be worse than letting it be blue.

## 6. Do's and Don'ts

### Do:
- **Do** reserve Signal Green (`#008048`) for go/active/live only — primary
  actions, selected cards, focused inputs, the active nav tab, live status.
- **Do** build depth from borders (`#E6E8EB`, 1.5px) and soft fills (`#F4F6F5`),
  keeping every surface flat except the primary button.
- **Do** set text on Signal Tint in Tint Ink (`#45735C`) — a darker shade of the
  fill's own hue, never neutral gray on color.
- **Do** carry hierarchy with weight and size in one family (800 headings → 500
  body), and keep body text in Secondary (`#686F7C`, AA), not light gray.
- **Do** reinforce every live/selected state with icon + label + position, never
  color alone (color-blind and daylight legibility).
- **Do** give the primary action real weight (56px, Signal Glow) so "tap here,
  something happens fast" is unmistakable.

### Don't:
- **Don't** ship the **generic ride-hail clone** look — no black-and-yellow, no
  anonymous map-with-a-pin as the whole identity. OkadaDrop is delivery; it looks like
  itself.
- **Don't** use **crypto/fintech flash** — no dark neon gradients, no
  glassmorphism, and never `background-clip: text` gradient text. Emphasis comes
  from weight, not effects.
- **Don't** drift into a **cold enterprise dashboard** — no sterile blue-gray
  SaaS chrome; the neutrals stay warm-white and human.
- **Don't** go **cluttered or cheap** — no cramped, ad-dense, low-trust layouts.
  White space is a trust signal here.
- **Don't** add a second shadow. The Signal Glow under the primary button is the
  only one. Reach for a border or `bg-soft` fill instead.
- **Don't** introduce a second font family or make headings lighter to enlarge
  them. One family; importance always moves heavier and darker.
- **Don't** use `border-left`/`border-right` colored stripes as accents; use a
  full border, a tint fill, or a leading green glyph chip.
- **Don't** hardcode a color in a text style or a widget. Read the ramp as
  `context.text` and colors as `context.soma`; a const can't know which scheme
  is in force, and the half-migrated screen is worse than no dark scheme at all.
