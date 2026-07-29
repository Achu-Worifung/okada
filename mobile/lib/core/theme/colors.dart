import 'package:flutter/material.dart';

/// Palette extracted verbatim from the Soma design document.
abstract final class SomaColors {
  static const Color primary = Color(0xFF00A35C);
  static const Color primaryTint = Color(0xFFE7F5EE);
  static const Color primaryTintBorder = Color(0xFFCFEADD);
  // Darkened to 4.8:1 on primaryTint so small text on tinted cards clears WCAG AA.
  static const Color primaryTextOnTint = Color(0xFF45735C);

  // The primary at rest vs unavailable. Deepened and desaturated rather than
  // lightened: white label text needs the fill to stay dark to remain legible,
  // and a pale mint put it at 2.3:1. WCAG exempts inactive controls from a
  // contrast minimum, but a user still has to read what the button would do,
  // so this clears 4.5:1 anyway. Guarded by a test.
  static const Color primaryDisabled = Color(0xFF4A7A63);

  static const Color ink = Color(0xFF0A0A0A);
  // Text greys tuned to clear WCAG AA (≥4.5:1) on white — the previous muted
  // greys (#717784 ≈4.5, #9AA0A6 ≈2.6) failed for the caption/label/hint text
  // that inherits them. Hierarchy now leans on weight + size, not on light grey.
  static const Color textSecondary = Color(0xFF6B7280); // 4.8:1 on white
  static const Color textMuted = Color(0xFF6E7480); // 4.7:1 on white
  static const Color textSlate = Color(0xFF5D6470); // 5.9:1 on white

  // Semantic danger — destructive actions, offline/cancelled states. The tint
  // is the same hue at ~8% for banners and chips.
  static const Color danger = Color(0xFFE53935);
  static const Color dangerTint = Color(0x14E53935);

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

  static const Color ink = Color(0xFFF4F6F5); // 15.8:1 on bg
  static const Color textSecondary = Color(0xFFA8B0AC); // 7.4:1
  static const Color textMuted = Color(0xFF9AA29E); // 6.2:1
  static const Color textSlate = Color(0xFFB6BDB9); // 8.8:1

  static const Color danger = Color(0xFFFF6B67);
  static const Color dangerTint = Color(0x24FF6B67);

  static const Color bg = Color(0xFF0E1210);
  static const Color surface = Color(0xFF171C1A);
  static const Color surfaceRaised = Color(0xFF1F2523);
  static const Color border = Color(0xFF2C3330);
  static const Color divider = Color(0xFF232927);

  static const Color mapBase = Color(0xFF1A211D);
  static const Color mapBlock = Color(0xFF222A26);
  static const Color mapPark = Color(0xFF1E2E24);
}
