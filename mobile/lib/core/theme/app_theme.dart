import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

import '../../shared/widgets/soma_bottom_nav.dart';
import 'colors.dart';
import 'palette.dart';

/// The Material themes; widgets read tokens from here or the token files.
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
    return _shared(base, SomaPalette.light);
  }

  /// The dark counterpart. See [SomaDarkColors] for what carries over from the
  /// light system and what deliberately doesn't. Screens pick this up through
  /// the [SomaPalette] extension registered below, read as `context.soma`.
  static ThemeData dark() {
    final base = ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      colorScheme: ColorScheme.fromSeed(
        seedColor: SomaDarkColors.primary,
        brightness: Brightness.dark,
        primary: SomaDarkColors.primary,
        surface: SomaDarkColors.surface,
        onSurface: SomaDarkColors.ink,
        error: SomaDarkColors.danger,
        outline: SomaDarkColors.border,
      ),
      scaffoldBackgroundColor: SomaDarkColors.bg,
    );
    return _shared(base, SomaPalette.dark);
  }

  static ThemeData _shared(ThemeData base, SomaPalette palette) => base.copyWith(
        textTheme: GoogleFonts.hankenGroteskTextTheme(base.textTheme),
        splashFactory: InkRipple.splashFactory,
        navigationBarTheme: somaNavigationBarTheme(palette),
        // Screens read colour from here via context.soma.
        extensions: [palette],
      );
}
