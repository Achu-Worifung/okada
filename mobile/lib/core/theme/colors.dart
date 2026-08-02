import 'package:flutter/material.dart';

/// Palette extracted verbatim from the OkadaDrop design document.
abstract final class SomaColors {
  // Signal Green. Deepened from #00A35C, which was only 3.3:1 against white —
  // and this colour has to clear AA in *both* directions: it is a fill carrying
  // a white label (the primary button, 16px/700, not large text by WCAG) and it
  // is itself small text on white (the active nav label at 12px, inline link
  // labels, green captions). Both readings are the same ratio, so one value
  // settles both. Tuned against the soft fills too, not just white.
  static const Color primary = Color(0xFF008048); // 5.0:1 white, 4.6:1 bgSoft
  static const Color primaryTint = Color(0xFFE7F5EE);
  static const Color primaryTintBorder = Color(0xFFCFEADD);
  // Darkened to 4.8:1 on primaryTint so small text on tinted cards clears WCAG AA.
  static const Color primaryTextOnTint = Color(0xFF45735C);

  // The primary at rest vs unavailable. This used to be a dark desaturated
  // green (#4A7A63) so that a *white* label stayed legible on it. Deepening
  // [primary] to clear AA collapsed that: the two fills landed 1.02:1 apart,
  // so enabled and disabled looked identical. Inverting the pair fixes it —
  // a flat soft fill with a muted label, which is both unmistakably inert and
  // the same shape the dark scheme already uses. WCAG exempts inactive
  // controls, but a user still has to read what the button would do, so the
  // label clears 4.5:1 anyway. Guarded by a test.
  static const Color primaryDisabled = bgSoft;

  // Label/glyph colour on a [primary] fill; the dark scheme cannot reuse white
  // here (see [SomaDarkColors.onPrimary]).
  static const Color onPrimary = Color(0xFFFFFFFF);

  /// On the soft [primaryDisabled] fill, so it takes the muted grey — same
  /// pairing as the dark scheme.
  static const Color onPrimaryDisabled = textMuted;

  /// The Signal Glow — DESIGN.md's one permitted shadow, spent under the
  /// primary button. The primary at 28%.
  static const Color primaryGlow = Color(0x47008048);

  static const Color ink = Color(0xFF0A0A0A);
  // Text greys tuned to clear WCAG AA (≥4.5:1) on white — the previous muted
  // greys (#717784 ≈4.5, #9AA0A6 ≈2.6) failed for the caption/label/hint text
  // that inherits them. Hierarchy now leans on weight + size, not on light grey.
  //
  // Tuned against every surface they land on, not just white: the earlier pair
  // (#6B7280, #6E7480) cleared AA on [surface] but fell to 4.25–4.45 on the
  // [bgSoft] / [bgSofter] fills, which is where captions on inset panels and
  // icon chips actually sit. The correction is ~3% of luminance — invisible
  // side by side, and the difference between claiming AA and holding it.
  static const Color textSecondary = Color(0xFF686F7C); // 4.6:1 on bgSofter
  static const Color textMuted = Color(0xFF6A6F7B); // 4.6:1 on bgSofter
  static const Color textSlate = Color(0xFF5D6470); // 5.4:1 on bgSofter

  // Semantic danger — destructive actions, offline/cancelled states. The tint
  // is the same hue at ~8% for banners and chips.
  // Deepened from #E53935 (4.2:1) for the same two-way reason as [primary]:
  // it fills the unread badge under 10px white text, and it *is* the text for
  // every error message and destructive label in the app, at 12–15px.
  static const Color danger = Color(0xFFD03430); // 5.0:1 white, 4.6:1 bgSoft
  static const Color dangerTint = Color(0x14D03430);

  /// Label colour on a solid [danger] fill — the unread badge, error chips.
  static const Color onDanger = Color(0xFFFFFFFF);

  static const Color surface = Color(0xFFFFFFFF);
  static const Color bgSoft = Color(0xFFF4F6F5);
  static const Color bgSofter = Color(0xFFF2F4F3);
  static const Color border = Color(0xFFE6E8EB);
  static const Color divider = Color(0xFFF0F1F3);

  // Stylised map backdrop tones (screens 04/10/11).
  static const Color mapBase = Color(0xFFE9EFEA);
  static const Color mapBlock = Color(0xFFDFE8E0);
  static const Color mapPark = Color(0xFFCFE3D2);
}

/// The dark scheme.
///
/// Riders work after dark and senders check on a package from bed, so this is a
/// designed counterpart rather than an inversion. Two things carry over from the
/// light system and two deliberately don't:
///
/// - Signal Green stays the one accent, but lifted to [SomaDarkColors.primary].
///   #00A35C is only 3.0:1 on a near-black surface, which fails AA for the label
///   text and small print that sit on it.
/// - Surfaces climb by tonal step (bg → surface → surfaceRaised) the way
///   Material 3 conveys elevation in dark, instead of the hairline-border trick
///   the light system uses. Borders remain, but subordinate.
/// - The green button glow is dropped. A glow on near-black reads as smear, and
///   in dark the button's own fill is already the brightest thing on screen —
///   the scarcity argument from DESIGN.md is satisfied without it.
abstract final class SomaDarkColors {
  // 6.1:1 on [bg] — clears AA for the body and label text that sits on tinted
  // chips, where the light scheme's #00A35C would land at 3.0:1.
  static const Color primary = Color(0xFF3DD98B);
  static const Color primaryTint = Color(0xFF10281D);
  static const Color primaryTintBorder = Color(0xFF1D4433);
  static const Color primaryTextOnTint = Color(0xFF7FE3AE);

  // The label on a primary fill flips with the fill. Lifting the green to clear
  // AA against near-black made it too light to carry white text — #FFFFFF on
  // #3DD98B is 1.7:1 — so the button's label goes dark instead (~11.8:1). This
  // is the pair that has to move together: any future change to [primary] must
  // re-check this, which the theme test does.
  static const Color onPrimary = bg;
  // The disabled fill in dark is [surfaceRaised], not a green, so the dark
  // label would vanish on it. Muted grey keeps the label readable (6.1:1)
  // while still reading as inert.
  static const Color onPrimaryDisabled = textMuted;

  static const Color ink = Color(0xFFF4F6F5); // 15.8:1 on bg
  static const Color textSecondary = Color(0xFFA8B0AC); // 7.4:1
  static const Color textMuted = Color(0xFF9AA29E); // 6.2:1
  static const Color textSlate = Color(0xFFB6BDB9); // 8.8:1

  static const Color danger = Color(0xFFFF6B67);
  static const Color dangerTint = Color(0x24FF6B67);

  // Same flip as [onPrimary], for the same reason: the red is lifted to stay
  // visible on near-black, which leaves white at 2.8:1 on it. Near-black on the
  // lifted red is 6.8:1.
  static const Color onDanger = bg;

  static const Color bg = Color(0xFF0E1210);
  static const Color surface = Color(0xFF171C1A);
  static const Color surfaceRaised = Color(0xFF1F2523);
  static const Color border = Color(0xFF2C3330);
  static const Color divider = Color(0xFF232927);

  // The map backdrop, light's three tones plus the two the *real* (Google) map
  // needs and an illustration never did: roads and water. They climb in one
  // narrow band above [mapBase] — water below it — so the tiles read as one
  // dark surface with structure, and the green route line drawn on top is the
  // brightest thing on the map. See `map_style.dart`.
  static const Color mapBase = Color(0xFF1A211D);
  static const Color mapPark = Color(0xFF1E2E24);
  static const Color mapBlock = Color(0xFF222A26);
  static const Color mapRoad = Color(0xFF2B3430);
  static const Color mapRoadMajor = Color(0xFF3A423E);

  /// Below [mapBase] — the Gulf of Guinea reads as a hole, not a surface. Kept
  /// in the same green-black family as everything else: a blue water tone would
  /// be the only blue in the app, and DESIGN.md rules out the blue-grey drift.
  static const Color mapWater = Color(0xFF0B1310);
}
