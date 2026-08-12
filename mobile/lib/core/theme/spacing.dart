import 'package:flutter/widgets.dart';

/// Spacing and radius scale used across the app (from the design's geometry).
abstract final class SomaSpacing {
  static const double xs = 6;
  static const double sm = 10;
  static const double md = 14;
  static const double lg = 18;
  static const double xl = 24;
  static const double xxl = 32;

  /// The horizontal gutter every screen actually uses.
  ///
  /// Was 22, which nothing referenced while twelve screens hardcoded 26. A
  /// token no one can use because it disagrees with the app is worse than no
  /// token: it makes the next person choose between matching the system and
  /// matching the screen next door. The value follows the screens.
  static const double screenPadding = 26;

  /// Standard height for single-line text fields and field-like controls.
  static const double fieldHeight = 58;

  static const double radiusButton = 16;
  static const double radiusCard = 18;
  static const double radiusField = 14;

  /// Fully rounded. DESIGN.md has always listed a pill radius; the code did
  /// not, so every chip in the app picked its own number (20, 999, 100).
  static const double radiusPill = 999;

  /// Material's minimum touch target, and the floor for anything tappable.
  /// Named because "48" appearing bare in a widget reads as a size choice
  /// rather than as the accessibility constraint it is.
  static const double minTapTarget = 48;

  /// The widest a column of prose is allowed to get, in logical pixels.
  ///
  /// At the body ramp's 16px this is a little under 70 characters — inside the
  /// 65–75ch measure that keeps a line scannable. Phones never reach it; it is
  /// what stops a tablet or a foldable from running a paragraph the full width
  /// of the glass.
  static const double maxTextColumn = 560;
}

/// Horizontal page gutter that holds text to [SomaSpacing.maxTextColumn].
///
/// Returns the 26px screen gutter on anything phone-width and centres the
/// column beyond that, so a screen written for a 360dp phone doesn't have to
/// know it might be opened on a tablet, a foldable, or a resized multi-window
/// pane. Full-bleed elements (maps, illustrations) stay outside this padding;
/// it is for reading measure, not for layout in general.
double somaGutter(BuildContext context) {
  final side =
      (MediaQuery.sizeOf(context).width - SomaSpacing.maxTextColumn) / 2;
  return side > SomaSpacing.screenPadding ? side : SomaSpacing.screenPadding;
}
