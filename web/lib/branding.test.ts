import { describe, expect, it } from "vitest";
import { brandTokens, contrast, parseHex, readableOn } from "./branding";

/**
 * A tenant's brand colour has no contrast guarantee — somebody will pick a
 * yellow — and an unreadable console is a bug a screenshot review misses and a
 * customer cannot.
 */
describe("readableOn", () => {
  const white = "#ffffff";
  const AA = 4.5;

  it("leaves a colour that already passes exactly as given", () => {
    // The brand's own Signal Green, which the token file already verifies.
    expect(readableOn("#008048", white)).toBe("#008048");
  });

  it("darkens a colour that fails until it passes", () => {
    const yellow = "#ffe600";
    expect(contrast(parseHex(yellow)!, parseHex(white)!)).toBeLessThan(AA);

    const fixed = readableOn(yellow, white)!;
    expect(contrast(parseHex(fixed)!, parseHex(white)!)).toBeGreaterThanOrEqual(AA);
  });

  it("darkens only as far as legibility needs", () => {
    // Nobody's brand is refused, and none is turned into black either.
    const fixed = readableOn("#ffe600", white)!;
    expect(fixed).not.toBe("#000000");
  });

  it("accepts the shorthand and alpha forms a person might paste", () => {
    expect(readableOn("#084", white)).toBeTruthy();
    expect(readableOn("#008048ff", white)).toBe("#008048");
  });

  it("returns null for something that is not a colour", () => {
    // The backend validates this too; belt and braces, because the value is
    // interpolated into a stylesheet.
    for (const bad of ["", "red", "#12", "#gggggg", "javascript:alert(1)"]) {
      expect(readableOn(bad, white)).toBeNull();
    }
  });
});

describe("brandTokens", () => {
  it("derives the whole tint ramp from one colour", () => {
    const tokens = brandTokens("#008048");
    expect(Object.keys(tokens).sort()).toEqual([
      "--color-signal",
      "--color-tint",
      "--color-tint-border",
      "--color-tint-ink",
    ]);
  });

  it("makes the tint ink readable against the tint, not against white", () => {
    // The subtle one. A colour readable on white can still vanish on its own
    // pale tint, which is exactly where this token is used.
    const tokens = brandTokens("#ffe600");
    const ink = parseHex(tokens["--color-tint-ink"])!;
    const tint = parseHex(tokens["--color-tint"])!;
    expect(contrast(ink, tint)).toBeGreaterThanOrEqual(4.5);
  });

  it("emits nothing when a fleet has set no colour", () => {
    // An absent brand must fall through to ours, not to an empty stylesheet.
    expect(brandTokens(null)).toEqual({});
    expect(brandTokens(undefined)).toEqual({});
    expect(brandTokens("not-a-colour")).toEqual({});
  });
});
