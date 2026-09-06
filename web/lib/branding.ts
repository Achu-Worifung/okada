/**
 * A fleet's brand colour, made safe to render.
 *
 * `app/globals.css` documents a verified WCAG AA contrast ratio for every
 * colour pairing on the site. A tenant-chosen colour has no such guarantee —
 * somebody will pick a yellow — and shipping it unchecked produces a console
 * whose primary button is invisible against its own background.
 *
 * So the colour is darkened until it passes, which is the "Darker-Hue Rule"
 * the token file already describes for our own palette. Nobody's brand is
 * refused; it is adjusted only as far as legibility requires, and a colour
 * that already passes is left exactly as given.
 *
 * Pure functions, no DOM: this is the first thing the test suite covers,
 * because an unreadable console is a bug a screenshot review can miss and a
 * customer cannot.
 */

/** WCAG AA for normal text. */
const AA_NORMAL = 4.5;

export type Rgb = { r: number; g: number; b: number };

export function parseHex(value: string): Rgb | null {
  const hex = value.trim().replace(/^#/, "");
  const full =
    hex.length === 3
      ? hex
          .split("")
          .map((c) => c + c)
          .join("")
      : hex.length === 8
        ? hex.slice(0, 6) // drop an alpha channel rather than reject the colour
        : hex;
  if (!/^[0-9a-fA-F]{6}$/.test(full)) return null;
  return {
    r: parseInt(full.slice(0, 2), 16),
    g: parseInt(full.slice(2, 4), 16),
    b: parseInt(full.slice(4, 6), 16),
  };
}

export function toHex({ r, g, b }: Rgb): string {
  const part = (n: number) =>
    Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, "0");
  return `#${part(r)}${part(g)}${part(b)}`;
}

/** Relative luminance, per WCAG 2.x. */
export function luminance({ r, g, b }: Rgb): number {
  const channel = (v: number) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

export function contrast(a: Rgb, b: Rgb): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/**
 * A version of `colour` that reads as AA against `on` (white by default — the
 * console's surface), darkened only as far as needed.
 *
 * Returns the input unchanged when it already passes, and gives up gracefully
 * at black: a colour that cannot reach AA even at zero luminance does not
 * exist, but the loop is bounded rather than trusting that.
 */
export function readableOn(
  colour: string,
  on: string = "#ffffff",
): string | null {
  const rgb = parseHex(colour);
  const surface = parseHex(on);
  if (!rgb || !surface) return null;

  let current = rgb;
  for (let i = 0; i < 40 && contrast(current, surface) < AA_NORMAL; i += 1) {
    // 5% of the remaining range per step: proportional, so a colour that is
    // nearly there moves a little and one that is far off moves a lot, and
    // neither overshoots into black.
    current = {
      r: current.r * 0.95,
      g: current.g * 0.95,
      b: current.b * 0.95,
    };
  }
  return toHex(current);
}

/** The tint ramp the console's `@theme` block expects, derived from one colour. */
export function brandTokens(primary: string | null | undefined): Record<string, string> {
  const base = primary ? parseHex(primary) : null;
  if (!base) return {};

  const signal = readableOn(toHex(base));
  if (!signal) return {};

  // The tint family is the same hue at low saturation — a background a fleet's
  // colour can sit on — and its ink is the readable form of the brand colour
  // *against that tint*, not against white.
  const tint = mix(base, { r: 255, g: 255, b: 255 }, 0.9);
  return {
    "--color-signal": signal,
    "--color-tint": toHex(tint),
    "--color-tint-border": toHex(mix(base, { r: 255, g: 255, b: 255 }, 0.75)),
    "--color-tint-ink": readableOn(toHex(base), toHex(tint)) ?? signal,
  };
}

function mix(a: Rgb, b: Rgb, weight: number): Rgb {
  return {
    r: a.r * (1 - weight) + b.r * weight,
    g: a.g * (1 - weight) + b.g * weight,
    b: a.b * (1 - weight) + b.b * weight,
  };
}
