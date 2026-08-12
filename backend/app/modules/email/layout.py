"""The one email shell every OkadaDrop message is built from.

Email is the one surface where the design system cannot be applied literally, so
this file is where the translation is decided once rather than per message:

* **Tables, not flex.** Outlook renders through Word; a flex or grid layout
  collapses to a single unstyled column there. Every structural element below is
  a table with explicit widths.
* **Inline styles carry the design.** Gmail strips most of a ``<style>`` block,
  so anything load-bearing is on the element. The head block holds only the two
  things that cannot be inlined — the mobile breakpoint and the dark scheme —
  and the mail is complete without both.
* **System sans, not Hanken Grotesk.** DESIGN.md's One-Family Rule assumes a
  bundled font; a mail client has none, and a web font is a blocked request or a
  privacy pixel depending on who you ask. The rule underneath it — one family,
  hierarchy from weight and size — survives the substitution intact.
* **No shadow, no glow.** The Signal Glow is stripped by Gmail and Outlook
  alike, so the primary action is carried by fill and size, which is the same
  argument the app makes with the glow added.

Colours are DESIGN.md §2 verbatim. Signal Green still means *go / active*: in an
email that is the one button, and nothing else is ever green.
"""
from __future__ import annotations

from collections.abc import Sequence
from html import escape

# --- palette (DESIGN.md §2) ------------------------------------------------

SURFACE = "#ffffff"
SOFT = "#f4f6f5"
BORDER = "#e6e8eb"
DIVIDER = "#f0f1f3"
INK = "#0a0a0a"
SECONDARY = "#686f7c"
SLATE = "#5d6470"
MUTED = "#6a6f7b"
SIGNAL = "#008048"
TINT = "#e7f5ee"
TINT_BORDER = "#cfeadd"
TINT_INK = "#45735c"
ON_SIGNAL = "#ffffff"

FONT = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, "
    "'Helvetica Neue', Helvetica, Arial, sans-serif"
)

# The mark: three concentric circles, the app's own (components/icons.tsx).
# Drawn as nested divs because there is no image to link to and a data URI is
# blocked by Gmail. Outlook ignores border-radius and renders three concentric
# squares, which still reads as a mark rather than as breakage.
_MARK_OUTER = "#d9ece4"  # Signal at 15% over white
_MARK_MID = "#b3d9c8"  # Signal at 30% over white

_HEAD_STYLES = f"""
    body {{ margin:0; padding:0; width:100%; background:{SOFT}; }}
    table {{ border-collapse:collapse; }}
    img {{ border:0; line-height:100%; }}
    a {{ color:{SIGNAL}; }}
    @media only screen and (max-width:600px) {{
      .shell {{ padding:16px 12px !important; }}
      .card {{ padding:28px 22px !important; }}
      .h1 {{ font-size:24px !important; }}
    }}
    @media (prefers-color-scheme: dark) {{
      body, .shell {{ background:#0e1210 !important; }}
      .card {{ background:#171c1a !important; border-color:#2d4135 !important; }}
      .ink, .h1 {{ color:#f2f9f4 !important; }}
      .secondary {{ color:#bacac0 !important; }}
      .muted, .foot {{ color:#9bada2 !important; }}
      .rule {{ background:#2d4135 !important; }}
      .panel {{ background:#20392b !important; border-color:#2d4135 !important; }}
      .panel-ink {{ color:#d9ece4 !important; }}
      .code {{ background:#0e1210 !important; border-color:#2d4135 !important;
               color:#bacac0 !important; }}
    }}
"""


def document(*, title: str, preheader: str, content: str) -> str:
    """Wrap rendered blocks in the shell: page, card, wordmark, footer.

    ``preheader`` is the line a client shows beside the subject in the list. Left
    unset it becomes whatever the first words of the body happen to be, which is
    the single cheapest thing to get right about a transactional mail.
    """
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="supported-color-schemes" content="light dark">
<title>{escape(title)}</title>
<style>{_HEAD_STYLES}</style>
</head>
<body style="margin:0;padding:0;background:{SOFT};">
<div style="display:none;font-size:1px;color:{SOFT};line-height:1px;max-height:0;\
max-width:0;opacity:0;overflow:hidden;">{escape(preheader)}\
{"&#847;&zwnj;&nbsp;" * 40}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" \
class="shell" style="background:{SOFT};padding:32px 16px;">
  <tr><td align="center">
    <!--[if mso]><table role="presentation" width="560" align="center" \
cellpadding="0" cellspacing="0"><tr><td><![endif]-->
    <!-- width="100%" + max-width, never width="560": a fixed table width is
         wider than a 360px phone and no max-width overrides the HTML attribute,
         so the card overflows and the whole mail scrolls sideways. Outlook is
         the one engine that ignores max-width, hence the ghost table above. -->
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" \
style="width:100%;max-width:560px;margin:0 auto;">
      <tr><td style="padding:0 0 20px 4px;">{_wordmark()}</td></tr>
      <tr><td class="card" style="background:{SURFACE};border:1px solid {BORDER};\
border-radius:18px;padding:36px 34px;">
        {content}
      </td></tr>
      <tr><td style="padding:22px 4px 0;">
        <p class="foot" style="margin:0;font-family:{FONT};font-size:13px;\
line-height:1.5;color:{MUTED};">
          OkadaDrop &middot; Accra, Ghana<br>
          You&rsquo;re getting this because someone used this address to create an
          OkadaDrop account. If that wasn&rsquo;t you, ignore this email &mdash;
          nothing happens until the link is opened.
        </p>
      </td></tr>
    </table>
    <!--[if mso]></td></tr></table><![endif]-->
  </td></tr>
</table>
</body>
</html>"""


def _wordmark() -> str:
    return f"""<table role="presentation" cellpadding="0" cellspacing="0"><tr>
  <td width="28" style="width:28px;">
    <div style="width:28px;height:28px;border-radius:14px;background:{_MARK_OUTER};\
text-align:center;font-size:0;line-height:28px;">
      <div style="display:inline-block;vertical-align:middle;width:17px;height:17px;\
border-radius:9px;background:{_MARK_MID};text-align:center;font-size:0;line-height:17px;">
        <div style="display:inline-block;vertical-align:middle;width:9px;height:9px;\
border-radius:5px;background:{SIGNAL};"></div>
      </div>
    </div>
  </td>
  <td style="padding-left:10px;font-family:{FONT};font-size:17px;font-weight:800;\
letter-spacing:-0.4px;color:{INK};" class="ink">OkadaDrop</td>
</tr></table>"""


# --- blocks ----------------------------------------------------------------


def esc(value: str) -> str:
    """Escape a value for inclusion in an inline-HTML block."""
    return escape(value)


def strong(value: str) -> str:
    """Emphasis inside a paragraph — weight, never colour, and never a second
    hue (there is no accent left to spend: green means go)."""
    return f'<strong style="font-weight:700;color:{INK};" class="ink">{escape(value)}</strong>'


def heading(text: str) -> str:
    """The one h1 per email. 800 and dark — importance moves heavier *and*
    darker, never lighter-and-bigger (DESIGN.md §3)."""
    return (
        f'<h1 class="h1" style="margin:0;font-family:{FONT};font-size:27px;'
        f"font-weight:800;line-height:1.18;letter-spacing:-0.5px;color:{INK};\">"
        f"{escape(text)}</h1>"
    )


def paragraph(text: str, *, tone: str = "body", top: int = 16) -> str:
    """Body copy. ``tone`` picks the ramp step: ``body`` for what the reader
    needs, ``muted`` for the caveat under it.

    Takes **inline HTML**, not plain text, so a sentence can carry a ``strong``.
    Every value that came from a user goes through :func:`esc` first — a store
    called ``Ama's <b>Kitchen``  is the whole reason that is a rule and not a
    convention. Same contract for :func:`panel`.
    """
    color = SECONDARY if tone == "body" else MUTED
    size = 16 if tone == "body" else 14
    cls = "secondary" if tone == "body" else "muted"
    return (
        f'<p class="{cls}" style="margin:{top}px 0 0;font-family:{FONT};'
        f'font-size:{size}px;line-height:1.6;color:{color};">{text}</p>'
    )


def button(label: str, url: str) -> str:
    """The primary action, and there is never more than one.

    A padded ``<a>`` inside a coloured cell rather than a styled ``<a>`` alone:
    Outlook drops padding from anchors, so without the cell the button collapses
    to green text. The whole cell is still the target everywhere else.
    """
    return f"""<table role="presentation" cellpadding="0" cellspacing="0" \
style="margin:26px 0 0;"><tr>
  <td bgcolor="{SIGNAL}" style="border-radius:16px;background:{SIGNAL};">
    <a href="{escape(url, quote=True)}" style="display:inline-block;padding:16px 26px;\
font-family:{FONT};font-size:16px;font-weight:700;line-height:1;color:{ON_SIGNAL};\
text-decoration:none;border-radius:16px;">{escape(label)}</a>
  </td>
</tr></table>"""


def fallback_link(url: str) -> str:
    """The URL as text, for every client that mangles the button and every
    reader who won't tap a link they can't see."""
    safe = escape(url, quote=True)
    return (
        f'<p class="muted" style="margin:24px 0 8px;font-family:{FONT};font-size:13px;'
        f'line-height:1.5;color:{MUTED};">Button not working? Paste this into your '
        f"browser:</p>"
        f'<p class="code" style="margin:0;padding:12px 14px;background:{SOFT};'
        f"border:1px solid {BORDER};border-radius:14px;font-family:ui-monospace,"
        f"SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;line-height:1.5;"
        f'color:{SECONDARY};word-break:break-all;"><a href="{safe}" '
        f'style="color:{SECONDARY};text-decoration:none;">{escape(url)}</a></p>'
    )


def rule() -> str:
    return (
        f'<div class="rule" style="height:1px;background:{DIVIDER};'
        f'font-size:0;line-height:0;margin:30px 0 0;">&nbsp;</div>'
    )


def steps(title: str, items: Sequence[tuple[str, str]]) -> str:
    """A genuinely ordered sequence — first this, then that.

    Numbers here carry information (the order is the point), which is the only
    thing that separates a real sequence from numbered scaffolding. They are
    **slate, not green**: an ordinal is not a live status, and the One Green
    Rule means the only green in this email is the button.

    The block is fenced off by a rule and opened by a 17px label, because the
    step titles are themselves 15px/700 ink — a section heading one weight step
    away from its own contents is not a heading, it is a fourth step.
    """
    rows = "".join(
        f"""<tr>
  <td width="26" valign="top" style="width:26px;padding:{0 if i == 0 else 16}px 0 0;\
font-family:{FONT};font-size:14px;font-weight:800;color:{SLATE};">{i + 1}</td>
  <td valign="top" style="padding:{0 if i == 0 else 16}px 0 0;">
    <p class="ink" style="margin:0;font-family:{FONT};font-size:15px;font-weight:700;\
line-height:1.35;color:{INK};">{escape(name)}</p>
    <p class="secondary" style="margin:3px 0 0;font-family:{FONT};font-size:14px;\
line-height:1.55;color:{SECONDARY};">{escape(body)}</p>
  </td>
</tr>"""
        for i, (name, body) in enumerate(items)
    )
    return f"""{rule()}
<p class="ink" style="margin:26px 0 0;font-family:{FONT};font-size:17px;\
font-weight:800;letter-spacing:-0.3px;line-height:1.25;color:{INK};">{escape(title)}</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" \
style="margin:16px 0 0;">{rows}</table>"""


def panel(text: str) -> str:
    """One quiet aside on the tinted fill — an expiry, a "you can ignore this".

    Text on Signal Tint takes Tint Ink, never a neutral gray (the Darker-Hue
    Rule).
    """
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="margin:24px 0 0;"><tr><td class="panel" style="background:{TINT};'
        f"border:1px solid {TINT_BORDER};border-radius:14px;padding:14px 16px;"
        f'font-family:{FONT};font-size:14px;line-height:1.55;color:{TINT_INK};" '
        f'><span class="panel-ink" style="color:{TINT_INK};">{text}</span>'
        f"</td></tr></table>"
    )


# --- plain text ------------------------------------------------------------


def text_document(*, lines: Sequence[str]) -> str:
    """The plain-text twin. Same words, no markup, one blank line between blocks.

    Written by hand per template rather than stripped from the HTML: a tag
    stripper produces a wall of prose with the URL buried in it, which is the
    one thing this part exists to make findable.
    """
    body = "\n\n".join(line for line in lines if line)
    return (
        f"{body}\n\n"
        "—\n"
        "OkadaDrop · Accra, Ghana\n"
        "You're getting this because someone used this address to create an "
        "OkadaDrop account. If that wasn't you, ignore this email — nothing "
        "happens until the link is opened.\n"
    )
