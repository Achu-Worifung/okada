import 'package:flutter/material.dart';

import 'colors.dart';

/// The semantic colour set, resolved from the active theme.
///
/// Screens read colour through `context.soma` rather than the const members of
/// [SomaColors], because a const can't know which scheme is in force. Going
/// through the theme is also what makes a live light/dark switch repaint: the
/// widget takes an inherited dependency on Theme, so it rebuilds when the
/// scheme changes. A global brightness flag read by static getters would update
/// the values but leave anything that didn't happen to rebuild showing the old
/// scheme — a half-dark screen, which is worse than staying light.
@immutable
class SomaPalette extends ThemeExtension<SomaPalette> {
  const SomaPalette({
    required this.primary,
    required this.primaryTint,
    required this.primaryTintBorder,
    required this.primaryTextOnTint,
    required this.primaryDisabled,
    required this.onPrimary,
    required this.onPrimaryDisabled,
    required this.primaryGlow,
    required this.ink,
    required this.textSecondary,
    required this.textMuted,
    required this.textSlate,
    required this.danger,
    required this.dangerTint,
    required this.onDanger,
    required this.surface,
    required this.surfaceRaised,
    required this.bgSoft,
    required this.bgSofter,
    required this.border,
    required this.divider,
    required this.mapBase,
    required this.mapBlock,
    required this.mapPark,
  });

  final Color primary;
  final Color primaryTint;
  final Color primaryTintBorder;
  final Color primaryTextOnTint;
  final Color primaryDisabled;

  /// Label and glyph colour on a [primary] fill, and on [primaryDisabled].
  /// These flip with the fill rather than being "white on the brand colour":
  /// dark's lifted green is too light for a white label.
  final Color onPrimary;
  final Color onPrimaryDisabled;

  /// The Signal Glow under the primary button, or null where the scheme spends
  /// no shadow. Null in dark: a green glow on near-black reads as smear, and
  /// the button's own fill is already the brightest thing on the screen, so
  /// DESIGN.md's scarcity argument is satisfied without it.
  final Color? primaryGlow;
  final Color ink;
  final Color textSecondary;
  final Color textMuted;
  final Color textSlate;
  final Color danger;
  final Color dangerTint;

  /// Label colour on a solid [danger] fill. Flips with the fill, like
  /// [onPrimary]: dark lifts the red past what white can sit on.
  final Color onDanger;
  final Color surface;

  /// One tonal step above [surface]. In dark this is how elevation reads; in
  /// light it collapses onto the soft background the flat system already uses.
  final Color surfaceRaised;
  final Color bgSoft;
  final Color bgSofter;
  final Color border;
  final Color divider;
  final Color mapBase;
  final Color mapBlock;
  final Color mapPark;

  static const light = SomaPalette(
    primary: SomaColors.primary,
    primaryTint: SomaColors.primaryTint,
    primaryTintBorder: SomaColors.primaryTintBorder,
    primaryTextOnTint: SomaColors.primaryTextOnTint,
    primaryDisabled: SomaColors.primaryDisabled,
    onPrimary: SomaColors.onPrimary,
    onPrimaryDisabled: SomaColors.onPrimaryDisabled,
    primaryGlow: SomaColors.primaryGlow,
    ink: SomaColors.ink,
    textSecondary: SomaColors.textSecondary,
    textMuted: SomaColors.textMuted,
    textSlate: SomaColors.textSlate,
    danger: SomaColors.danger,
    dangerTint: SomaColors.dangerTint,
    onDanger: SomaColors.onDanger,
    surface: SomaColors.surface,
    surfaceRaised: SomaColors.bgSofter,
    bgSoft: SomaColors.bgSoft,
    bgSofter: SomaColors.bgSofter,
    border: SomaColors.border,
    divider: SomaColors.divider,
    mapBase: SomaColors.mapBase,
    mapBlock: SomaColors.mapBlock,
    mapPark: SomaColors.mapPark,
  );

  static const dark = SomaPalette(
    primary: SomaDarkColors.primary,
    primaryTint: SomaDarkColors.primaryTint,
    primaryTintBorder: SomaDarkColors.primaryTintBorder,
    primaryTextOnTint: SomaDarkColors.primaryTextOnTint,
    // The light disabled fill is a desaturated green that only works against
    // white; on near-black the raised surface is what reads as "inert".
    primaryDisabled: SomaDarkColors.surfaceRaised,
    onPrimary: SomaDarkColors.onPrimary,
    onPrimaryDisabled: SomaDarkColors.onPrimaryDisabled,
    // See [primaryGlow]: the one shadow in the light system is dropped here.
    primaryGlow: null,
    ink: SomaDarkColors.ink,
    textSecondary: SomaDarkColors.textSecondary,
    textMuted: SomaDarkColors.textMuted,
    textSlate: SomaDarkColors.textSlate,
    danger: SomaDarkColors.danger,
    dangerTint: SomaDarkColors.dangerTint,
    onDanger: SomaDarkColors.onDanger,
    surface: SomaDarkColors.surface,
    surfaceRaised: SomaDarkColors.surfaceRaised,
    bgSoft: SomaDarkColors.bg,
    bgSofter: SomaDarkColors.surfaceRaised,
    border: SomaDarkColors.border,
    divider: SomaDarkColors.divider,
    mapBase: SomaDarkColors.mapBase,
    mapBlock: SomaDarkColors.mapBlock,
    mapPark: SomaDarkColors.mapPark,
  );

  @override
  SomaPalette copyWith() => this;

  @override
  SomaPalette lerp(ThemeExtension<SomaPalette>? other, double t) {
    // Snap at the midpoint rather than interpolating. A cross-fade through the
    // in-between greys briefly puts text at unreadable contrast, and the scheme
    // switch is a state change, not a transition worth watching.
    if (other is! SomaPalette) return this;
    return t < 0.5 ? this : other;
  }
}

extension SomaPaletteContext on BuildContext {
  /// The active scheme's colours. Taking this creates the Theme dependency that
  /// makes the widget repaint when light/dark changes.
  SomaPalette get soma =>
      Theme.of(this).extension<SomaPalette>() ?? SomaPalette.light;
}
