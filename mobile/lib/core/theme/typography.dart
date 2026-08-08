import 'package:flutter/material.dart';

import 'palette.dart';

/// The bundled family name, as declared in pubspec.yaml. Shipped with the app
/// rather than fetched, so the ramp renders on a cold start with no network.
const somaFontFamily = 'HankenGrotesk';

/// Hanken Grotesk type ramp, resolved against the active colour scheme.
///
/// The ramp carries colour rather than leaving it to the call site, because in
/// this system colour *is* part of hierarchy: headings are ink, body is
/// secondary grey, captions are muted (DESIGN.md's Weighted-Hierarchy Rule).
/// That is also why the ramp cannot be a set of consts — the same [caption] has
/// to be a dark grey on white and a light grey on near-black, and a const can't
/// know which scheme is in force. Read it as `context.text`, the type-side
/// counterpart of `context.soma`, and for the same reason: taking it creates the
/// Theme dependency that repaints the widget when the scheme changes.
@immutable
class SomaTextTheme {
  const SomaTextTheme(this._palette);

  final SomaPalette _palette;

  TextStyle _base(
    double size,
    FontWeight weight,
    Color color, {
    double? height,
    double? spacing,
  }) {
    return TextStyle(
      fontFamily: somaFontFamily,
      fontSize: size,
      fontWeight: weight,
      color: color,
      height: height,
      letterSpacing: spacing,
    );
  }

  // Ink-level: the styles that carry a screen's hierarchy.
  TextStyle get display =>
      _base(30, FontWeight.w800, _palette.ink, height: 1.14, spacing: -0.6);
  TextStyle get h1 =>
      _base(27, FontWeight.w800, _palette.ink, height: 1.18, spacing: -0.5);
  // The leading taper used to stop after h1, which was fine while every h2 and
  // h3 in the app was a one-or-two-word screen title. The legal documents put
  // multi-word headings at these sizes — six of the terms' nineteen wrap at a
  // phone measure — and an unset height falls back to the font's own loose
  // default, so a wrapped heading read as two loosely-stacked lines rather than
  // one block. Continuing the taper (1.14 → 1.18 → 1.20 → 1.22) costs a single-
  // line title about a pixel of box height and nothing else.
  TextStyle get h2 =>
      _base(21, FontWeight.w800, _palette.ink, height: 1.2, spacing: -0.4);
  TextStyle get h3 => _base(18, FontWeight.w800, _palette.ink, height: 1.22);
  TextStyle get titleM => _base(17, FontWeight.w700, _palette.ink);
  TextStyle get label => _base(15, FontWeight.w600, _palette.ink);
  TextStyle get labelBold => _base(14, FontWeight.w700, _palette.ink);

  // Subordinate: deliberately quieter than ink, per the Weighted-Hierarchy
  // Rule. Both greys clear AA against their own scheme's surfaces.
  TextStyle get body =>
      _base(16, FontWeight.w500, _palette.textSecondary, height: 1.5);
  TextStyle get caption => _base(13, FontWeight.w500, _palette.textMuted);
  TextStyle get small => _base(12, FontWeight.w500, _palette.textMuted);

  /// The primary button's label. Sits on a [SomaPalette.primary] fill, so it
  /// takes [SomaPalette.onPrimary] — white in light, near-black in dark, where
  /// the green is lifted too far for a white label to clear AA.
  TextStyle get button => _base(16, FontWeight.w700, _palette.onPrimary);
}

extension SomaTextContext on BuildContext {
  /// The active scheme's type ramp. See [SomaTextTheme] for why this is read
  /// from context rather than from consts.
  SomaTextTheme get text => SomaTextTheme(soma);
}
