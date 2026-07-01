import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

import 'colors.dart';

/// The single Material theme; widgets read tokens from here or the token files.
abstract final class SomaTheme {
  static ThemeData light() {
    final base = ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(
        seedColor: SomaColors.primary,
        primary: SomaColors.primary,
        surface: SomaColors.surface,
      ),
      scaffoldBackgroundColor: SomaColors.surface,
    );
    return base.copyWith(
      textTheme: GoogleFonts.hankenGroteskTextTheme(base.textTheme),
      splashFactory: InkRipple.splashFactory,
    );
  }
}
