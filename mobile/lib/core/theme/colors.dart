import 'package:flutter/material.dart';

/// Palette extracted verbatim from the Soma design document.
abstract final class SomaColors {
  static const Color primary = Color(0xFF00A35C);
  static const Color primaryTint = Color(0xFFE7F5EE);
  static const Color primaryTintBorder = Color(0xFFCFEADD);
  static const Color primaryTextOnTint = Color(0xFF5D8A76);

  static const Color ink = Color(0xFF0A0A0A);
  static const Color textSecondary = Color(0xFF717784);
  static const Color textMuted = Color(0xFF9AA0A6);
  static const Color textSlate = Color(0xFF5D6470);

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
