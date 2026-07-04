---
name: Soma
description: Fast, trustworthy peer-to-peer okada package delivery for Ghana.
colors:
  primary: "#00A35C"
  primary-tint: "#E7F5EE"
  primary-tint-border: "#CFEADD"
  primary-on-tint: "#45735C"
  ink: "#0A0A0A"
  text-secondary: "#6B7280"
  text-slate: "#5D6470"
  text-muted: "#6E7480"
  surface: "#FFFFFF"
  bg-soft: "#F4F6F5"
  bg-softer: "#F2F4F3"
  border: "#E6E8EB"
  divider: "#F0F1F3"
  danger: "#E53935"
  danger-tint: "#14E53935"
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

# Design System: Soma

## 1. Overview

**Creative North Star: "The Trusted Courier"**

Soma carries someone's parcel across Accra on the back of a motorbike, and the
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

This system explicitly rejects the four things Soma must never be: the **generic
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
- **Signal Green** (`#00A35C`): The identity color and the only saturated hue in
  the system. Reserved for forward motion — primary buttons, the active nav tab,
  selected states, focused inputs, and live delivery status. When Signal Green
  appears, it means *go, active, on its way*. It is never decoration.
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
- **Secondary Text** (`#6B7280`): Body copy and supporting text on white
  (~4.8:1, AA).
- **Slate** (`#5D6470`): Glyphs and icons inside neutral chips/tiles (~5.9:1).
- **Muted** (`#6E7480`): Captions, placeholders, hint text (~4.7:1, AA). The
  quietest gray that still clears AA — at the daylight-legibility floor, muted
  and secondary converge; hierarchy is carried by weight and size, never by a
  gray light enough to fail contrast.
- **Surface** (`#FFFFFF`): The canvas. Screen background and card fill.
- **Soft** (`#F4F6F5`) / **Softer** (`#F2F4F3`): Off-white fills for icon chips,
  inset panels, and quiet inputs. This is how the system layers *without* shadow.
- **Border** (`#E6E8EB`): The default hairline (1.5px) around inputs and cards.
- **Divider** (`#F0F1F3`): Even quieter — row separators and the nav top edge.

### Semantic
- **Danger** (`#E53935`) / **Danger Tint** (`#14E53935`, ~8%): The one non-green
  accent, scoped strictly to destructive and failure states — delete/cancel
  actions, the offline/cancelled tracking states, and payment-error banners.
  Never decorative; if it isn't a destructive action or an error, it isn't red.

### Tertiary (map backdrop only)
- **Map Base / Block / Park** (`#E9EFEA` / `#DFE8E0` / `#CFE3D2`): The stylised
  green-gray tones of the illustrated map surface. Scoped strictly to the map
  backdrop; never borrow them for UI chrome.

### Named Rules
**The One Green Rule.** Signal Green means *go / active / live* and nothing else.
If green appears on a surface that isn't a primary action, a selection, or a live
status, it's wrong — desaturate it to a neutral. Its rarity is what makes it read.

**The Darker-Hue Rule.** Text on a colored fill is never gray. On Signal Tint use
Tint Ink (`#45735C`); a darker shade of the fill's own hue, never a neutral gray
laid over color.

## 3. Typography

**Display / Body / Label Font:** Hanken Grotesk (with `system-ui, sans-serif`)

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
  brand mark as much as an elevation.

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
- **States:** Ink-ripple on press; disabled/busy drops to 60% opacity and swaps
  the label for a white spinner. No color change on disable — opacity carries it.

### Cards / Selection Tiles
- **Corner Style:** 18px radius (`radiusCard`); bottom sheets open at 26px top corners.
- **Background:** White at rest; **Signal Tint** (`#E7F5EE`) when selected/active.
- **Border:** 1.5px. Selection controls (package size, schedule, payment) shift
  to a full **Signal Green** (`#00A35C`) border for unambiguous feedback and pair
  it with a check/radio glyph. The softer **Tint Border** (`#CFEADD`) is reserved
  for the *recommended* role card on welcome — emphasis, not selection.
- **Shadow Strategy:** None. See Elevation — separation is border + fill only.
- **Internal Padding:** 16px. Selection is shown by the tint+border swap, plus a
  green glyph chip, never by a shadow or scale bump.

### Inputs / Fields
- **Style:** White fill, 1.5px `#E6E8EB` border, 14px radius, 58px tall so forms
  line up on a shared baseline.
- **Focus:** Border shifts to Signal Green (`#00A35C`). No glow, no fill change —
  a single decisive border color says "active."
- **Placeholder:** Muted (`#6E7480`) at the field's own weight; never lighter.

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

## 6. Do's and Don'ts

### Do:
- **Do** reserve Signal Green (`#00A35C`) for go/active/live only — primary
  actions, selected cards, focused inputs, the active nav tab, live status.
- **Do** build depth from borders (`#E6E8EB`, 1.5px) and soft fills (`#F4F6F5`),
  keeping every surface flat except the primary button.
- **Do** set text on Signal Tint in Tint Ink (`#45735C`) — a darker shade of the
  fill's own hue, never neutral gray on color.
- **Do** carry hierarchy with weight and size in one family (800 headings → 500
  body), and keep body text in Secondary (`#6B7280`, AA), not light gray.
- **Do** reinforce every live/selected state with icon + label + position, never
  color alone (color-blind and daylight legibility).
- **Do** give the primary action real weight (56px, Signal Glow) so "tap here,
  something happens fast" is unmistakable.

### Don't:
- **Don't** ship the **generic ride-hail clone** look — no black-and-yellow, no
  anonymous map-with-a-pin as the whole identity. Soma is delivery; it looks like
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
