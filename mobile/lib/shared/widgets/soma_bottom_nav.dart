import 'package:flutter/material.dart';

import '../../core/theme/typography.dart';
import '../../core/theme/palette.dart';

/// The three-tab bottom navigation (Home / Activity / Account).
///
/// Material 3's [NavigationBar] rather than a hand-rolled row of taps. The
/// difference that matters isn't the pill indicator: the platform component
/// announces "Home, tab 1 of 3" and its selected state to a screen reader,
/// makes the whole segment tappable instead of just the padded label, and
/// grows with the system font size on its own. All three were missing before.
class SomaBottomNav extends StatelessWidget {
  const SomaBottomNav({super.key, this.currentIndex = 0, this.onTap});

  final int currentIndex;
  final ValueChanged<int>? onTap;

  static const _items = [
    (Icons.home_outlined, Icons.home, 'Home'),
    (Icons.receipt_long_outlined, Icons.receipt_long, 'Activity'),
    (Icons.person_outline, Icons.person, 'Account'),
  ];

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        border: Border(top: BorderSide(color: context.soma.divider)),
      ),
      child: NavigationBar(
        selectedIndex: currentIndex,
        onDestinationSelected: onTap,
        backgroundColor: context.soma.surface,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        indicatorColor: context.soma.primaryTint,
        // The label is always visible: icon-only navigation is a recognition
        // failure for first-time and mixed-literacy users, who are in scope.
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
        destinations: [
          for (final (outlined, filled, label) in _items)
            NavigationDestination(
              icon: Icon(outlined, color: context.soma.textMuted),
              selectedIcon: Icon(filled, color: context.soma.primary),
              label: label,
            ),
        ],
      ),
    );
  }
}

/// Shared [NavigationBar] theming so the bar reads as OkadaDrop rather than stock
/// Material, without giving up the component's built-in behaviour.
NavigationBarThemeData somaNavigationBarTheme(SomaPalette palette) =>
    NavigationBarThemeData(
      labelTextStyle: WidgetStateProperty.resolveWith(
        // This builds the theme, so it runs before any context can read it —
        // hence the ramp is constructed from the palette directly rather than
        // through `context.text`.
        (states) => SomaTextTheme(palette).small.copyWith(
          fontWeight: FontWeight.w600,
          color: states.contains(WidgetState.selected)
              ? palette.primary
              : palette.textMuted,
        ),
      ),
    );
