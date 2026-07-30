import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/theme/palette.dart';
import '../../../../core/theme/theme_controller.dart';
import '../../../../core/theme/typography.dart';

/// The appearance choice: follow the phone, or pin light or dark.
///
/// A segmented button rather than a row of tiles or a sub-screen. The choice is
/// three mutually exclusive options with short labels, which is exactly what
/// Material 3 spends this component on, and it settles the choice in one tap
/// without leaving the Account tab — the result is visible behind it as the
/// scheme repaints, which is the whole feedback loop.
class AppearanceSelector extends ConsumerWidget {
  const AppearanceSelector({super.key});

  static const _options = [
    (ThemeMode.system, 'System'),
    (ThemeMode.light, 'Light'),
    (ThemeMode.dark, 'Dark'),
  ];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final soma = context.soma;
    final mode = ref.watch(themeModeProvider);

    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 4),
      child: SizedBox(
        width: double.infinity,
        child: SegmentedButton<ThemeMode>(
          segments: [
            for (final (value, label) in _options)
              ButtonSegment(
                value: value,
                label: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis),
                // Spoken as "System, selected" rather than leaving the state to
                // the tick alone.
                tooltip: label,
              ),
          ],
          selected: {mode},
          onSelectionChanged: (selection) =>
              ref.read(themeModeProvider.notifier).select(selection.first),
          // The tick is what says "this one", so the choice survives both
          // colour-blindness and the glare of direct sunlight.
          showSelectedIcon: true,
          style: ButtonStyle(
            // 48dp minimum touch target; the width is shared three ways by the
            // parent, so only the height is pinned here.
            minimumSize: const WidgetStatePropertyAll(Size(0, 48)),
            textStyle: WidgetStatePropertyAll(context.text.label),
            backgroundColor: WidgetStateProperty.resolveWith(
              (states) => states.contains(WidgetState.selected)
                  ? soma.primaryTint
                  : soma.surface,
            ),
            foregroundColor: WidgetStateProperty.resolveWith(
              (states) => states.contains(WidgetState.selected)
                  // Text on a tint is a darker shade of the tint's own hue,
                  // never a neutral grey over colour.
                  ? soma.primaryTextOnTint
                  : soma.textSecondary,
            ),
            side: WidgetStateProperty.resolveWith(
              (states) => BorderSide(
                color: states.contains(WidgetState.selected)
                    ? soma.primary
                    : soma.border,
                width: 1.5,
              ),
            ),
            shape: const WidgetStatePropertyAll(StadiumBorder()),
          ),
        ),
      ),
    );
  }
}
