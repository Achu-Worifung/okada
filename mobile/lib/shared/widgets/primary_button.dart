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

  /// Material's standard state-change window.
  ///
  /// The button coming alive is the moment the consent gate — and every form in
  /// the app — has been building to, and it used to arrive between two frames:
  /// fill, hairline, glow and label all swapping at once. 240ms on an ease-out
  /// quart reads as the button *becoming* tappable instead of being replaced by
  /// a different button. It is the only motion this component has, which is the
  /// point: the one state change worth animating is the one that says "you can
  /// do the thing now".
  static const _stateChange = Duration(milliseconds: 240);
  static const _easeOutQuart = Cubic(0.25, 1, 0.5, 1);

  @override
  Widget build(BuildContext context) {
    final enabled = onPressed != null && !busy;
    // Busy is not the same as unavailable, and they stopped looking the same
    // once the disabled fill became a flat soft grey. A working button keeps
    // its green — the action is happening — and only loses the tap; a button
    // with nothing behind it goes inert.
    final live = onPressed != null;

    // Android's "Remove animations" is an accessibility setting, not a taste:
    // honour it with an instant cut rather than merely a quicker animation.
    final duration =
        MediaQuery.disableAnimationsOf(context) ? Duration.zero : _stateChange;

    return Semantics(
      button: true,
      enabled: enabled,
      // The busy state swaps the label out for a spinner, which would otherwise
      // leave the button with no accessible name mid-operation. Name it here so
      // it keeps announcing itself, and say that it's working.
      label: busy ? '$label, in progress' : label,
      excludeSemantics: true,
      // One driver for the whole transition, so fill, hairline, glow and label
      // move together rather than racing each other. `begin == end` makes the
      // first build settle instead of animating — a screen arriving with a live
      // button should not fade it in — while a later change to `live` animates
      // from wherever the button currently is.
      child: TweenAnimationBuilder<double>(
        tween: Tween<double>(begin: live ? 1 : 0, end: live ? 1 : 0),
        duration: duration,
        curve: _easeOutQuart,
        builder: (context, t, _) => _surface(context, t, enabled, duration),
      ),
    );
  }

  /// Everything that differs between inert and live, interpolated by [t].
  Widget _surface(
    BuildContext context,
    double t,
    bool enabled,
    Duration duration,
  ) {
    final soma = context.soma;
    final radius = BorderRadius.circular(SomaSpacing.radiusButton);

    // A flat 0.6 opacity over the whole button took the white label to roughly
    // 2.6:1 on the faded green — below AA while still looking like live text. A
    // dedicated disabled fill keeps the label at full strength and lets contrast
    // be a decision rather than a side effect.
    final fill = Color.lerp(soma.primaryDisabled, soma.primary, t)!;
    // The label sits on the fill, so it travels with it: white on the light
    // green, near-black on the lifted dark green, muted grey when inert.
    final onFill = Color.lerp(soma.onPrimaryDisabled, soma.onPrimary, t)!;
    // The green fill defines its own edge; the soft disabled fill does not — it
    // is barely a step off a white screen — so it takes the hairline the rest of
    // the flat system uses to bound a surface. It fades out as the green
    // arrives, rather than being switched off under it.
    final edge = soma.border.withValues(alpha: 1 - t);

    // DESIGN.md spends the app's only shadow on this button, to mark it as the
    // thing to tap. An untappable button shouldn't keep making that promise, so
    // the glow rides the same value — and the dark scheme has no glow at all,
    // where it would read as smear.
    final glow = soma.primaryGlow;

    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: radius,
        boxShadow: glow != null && t > 0
            ? [
                BoxShadow(
                  color: glow.withValues(alpha: glow.a * t),
                  blurRadius: 22,
                  offset: const Offset(0, 10),
                ),
              ]
            : null,
      ),
      child: Material(
        color: fill,
        shape: RoundedRectangleBorder(
          borderRadius: radius,
          side: BorderSide(color: edge, width: 1.5),
        ),
        child: InkWell(
          borderRadius: radius,
          onTap: enabled ? onPressed : null,
          // A minimum, not a fixed height: Android font size goes to 200% and
          // the label has to be allowed to grow the button rather than overflow
          // it. 56 stays the resting height at normal scale.
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 56),
            // heightFactor pins the height to the content; a plain Center would
            // expand to whatever vertical space is going, which under the loose
            // constraints of a Column means the whole screen.
            child: Align(
              heightFactor: 1,
              // Label and spinner are the same button in two states, so they
              // cross rather than cut. Same window as the fill.
              child: AnimatedSwitcher(
                duration: duration,
                child: busy
                    ? SizedBox(
                        height: 22,
                        width: 22,
                        child: CircularProgressIndicator(
                          strokeWidth: 2.4,
                          valueColor: AlwaysStoppedAnimation(onFill),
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
                                style:
                                    context.text.button.copyWith(color: onFill),
                                textAlign: TextAlign.center,
                              ),
                            ),
                            if (trailingArrow) ...[
                              const SizedBox(width: 8),
                              Icon(
                                Icons.arrow_forward,
                                color: onFill,
                                size: 20,
                              ),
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
