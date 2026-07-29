import 'package:flutter/material.dart';

import '../../core/theme/spacing.dart';
import '../../core/theme/typography.dart';
import '../../core/theme/palette.dart';

/// The app's primary call-to-action: green, rounded, with the design's signature
/// elevation. Handles a busy/loading state and an optional trailing arrow.
class PrimaryButton extends StatelessWidget {
  const PrimaryButton({
    super.key,
    required this.label,
    this.onPressed,
    this.busy = false,
    this.trailingArrow = false,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool busy;
  final bool trailingArrow;

  @override
  Widget build(BuildContext context) {
    final enabled = onPressed != null && !busy;
    // The busy state swaps the label out for a spinner, which would otherwise
    // leave the button with no accessible name mid-operation. Name it here so
    // it keeps announcing itself, and say that it's working.
    return Semantics(
      button: true,
      enabled: enabled,
      label: busy ? '$label, in progress' : label,
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
          // DESIGN.md spends the app's only shadow on this button, to mark it
          // as the thing to tap. An untappable button shouldn't keep making
          // that promise, so the glow goes with the enabled state.
          boxShadow: enabled
              ? const [
                  BoxShadow(
                    color: Color(0x4700A35C), // rgba(0,163,92,.28)
                    blurRadius: 22,
                    offset: Offset(0, 10),
                  ),
                ]
              : null,
        ),
        child: Material(
          // A flat 0.6 opacity over the whole button took the white label to
          // roughly 2.6:1 on the faded green — below AA while still looking
          // like live text. A dedicated disabled fill keeps the label at full
          // strength and lets contrast be a decision rather than a side effect.
          color: enabled ? context.soma.primary : context.soma.primaryDisabled,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
          child: InkWell(
            borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
            onTap: enabled ? onPressed : null,
            // A minimum, not a fixed height: Android font size goes to 200% and
            // the label has to be allowed to grow the button rather than
            // overflow it. 56 stays the resting height at normal scale.
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 56),
              // heightFactor pins the height to the content; a plain Center
              // would expand to whatever vertical space is going, which under
              // the loose constraints of a Column means the whole screen.
              child: Align(
                heightFactor: 1,
                child: busy
                    ? const SizedBox(
                        height: 22,
                        width: 22,
                        child: CircularProgressIndicator(
                          strokeWidth: 2.4,
                          valueColor: AlwaysStoppedAnimation(Colors.white),
                        ),
                      )
                    : Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 20,
                          vertical: 12,
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            // Flexible so a scaled-up label wraps inside the
                            // button instead of running past its edges.
                            Flexible(
                              child: Text(
                                label,
                                style: SomaText.button,
                                textAlign: TextAlign.center,
                              ),
                            ),
                            if (trailingArrow) ...[
                              const SizedBox(width: 8),
                              const Icon(Icons.arrow_forward, color: Colors.white, size: 20),
                            ],
                          ],
                        ),
                      ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
