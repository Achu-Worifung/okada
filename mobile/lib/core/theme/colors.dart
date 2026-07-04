import 'package:flutter/material.dart';

/// Palette extracted verbatim from the Soma design document.
abstract final class SomaColors {
  static const Color primary = Color(0xFF00A35C);
  static const Color primaryTint = Color(0xFFE7F5EE);
  static const Color primaryTintBorder = Color(0xFFCFEADD);
  // Darkened to 4.8:1 on primaryTint so small text on tinted cards clears WCAG AA.
  static const Color primaryTextOnTint = Color(0xFF45735C);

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
