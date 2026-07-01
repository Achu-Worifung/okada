import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

import 'colors.dart';

/// Hanken Grotesk type ramp matching the design's font weights/sizes.
abstract final class SomaText {
  static TextStyle _base(double size, FontWeight weight, {Color? color, double? height, double? spacing}) {
    return GoogleFonts.hankenGrotesk(
      fontSize: size,
      fontWeight: weight,
      color: color ?? SomaColors.ink,
      height: height,
      letterSpacing: spacing,
    );
  }

  static TextStyle get display => _base(30, FontWeight.w800, height: 1.14, spacing: -0.6);
  static TextStyle get h1 => _base(27, FontWeight.w800, height: 1.18, spacing: -0.5);
  static TextStyle get h2 => _base(21, FontWeight.w800, spacing: -0.4);
  static TextStyle get h3 => _base(18, FontWeight.w800);
  static TextStyle get titleM => _base(17, FontWeight.w700);
  static TextStyle get body => _base(16, FontWeight.w500, color: SomaColors.textSecondary, height: 1.5);
  static TextStyle get label => _base(15, FontWeight.w600);
  static TextStyle get labelBold => _base(14, FontWeight.w700);
  static TextStyle get caption => _base(13, FontWeight.w500, color: SomaColors.textMuted);
  static TextStyle get small => _base(12, FontWeight.w500, color: SomaColors.textMuted);
  static TextStyle get button => _base(16, FontWeight.w700, color: Colors.white);
}
