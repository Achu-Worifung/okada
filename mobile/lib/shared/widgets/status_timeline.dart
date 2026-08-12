import 'package:flutter/material.dart';

import '../../core/theme/typography.dart';
import '../../core/theme/palette.dart';

/// Progress through a fixed sequence of states: filled dots behind you, a
/// growing connector to the one you're on, hollow dots ahead.
///
/// This was written for live delivery tracking and hard-wired to
/// `DeliveryStatus`. Marketplace orders have the same shape — six states, one
/// direction, no going back — and shipped a static coloured rectangle instead,
/// which is the one thing DESIGN.md says a status surface must never be. Taking
/// the enum out of the widget is the whole change; both flows now show progress
/// the same way, because it is the same thing.
///
/// Completion is carried by a checkmark as well as the green, so the sequence
/// survives colour-blindness and daylight, and the whole row is announced as
/// "Step 3 of 6" rather than as eleven unlabelled shapes.
class StatusTimeline extends StatelessWidget {
  const StatusTimeline({
    super.key,
    required this.step,
    required this.stepCount,
    this.label,
  });

  /// Zero-based index of the state currently reached.
  final int step;

  final int stepCount;

  /// Rendered under the track when given. Tracking doesn't use it (the sheet
  /// says the status right above); the order screen does, because the timeline
  /// is the only thing naming the state.
  final String? label;

  @override
  Widget build(BuildContext context) {
    final target = step.clamp(0, stepCount - 1).toDouble();
    final reduceMotion = MediaQuery.disableAnimationsOf(context);

    return Semantics(
      label: label == null
          ? 'Step ${target.toInt() + 1} of $stepCount'
          : '${label!}. Step ${target.toInt() + 1} of $stepCount',
      excludeSemantics: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          TweenAnimationBuilder<double>(
            tween: Tween<double>(end: target),
            duration: Duration(milliseconds: reduceMotion ? 1 : 400),
            curve: Curves.easeOutCubic,
            builder: (context, value, _) => Row(
              children: [
                for (var i = 0; i < stepCount; i++) ...[
                  _TimelineDot(over: value - i),
                  if (i != stepCount - 1)
                    Expanded(
                      child: _TimelineConnector(fill: (value - i).clamp(0.0, 1.0)),
                    ),
                ],
              ],
            ),
          ),
          if (label != null) ...[
            const SizedBox(height: 10),
            Text(label!, style: context.text.titleM),
          ],
        ],
      ),
    );
  }
}

class _TimelineDot extends StatelessWidget {
  const _TimelineDot({required this.over});

  /// Animated distance past this step: >= 0 reached, >= 1 completed.
  final double over;

  @override
  Widget build(BuildContext context) {
    final reached = over >= -0.01;
    final completed = over >= 1.0;
    return Container(
      width: 16,
      height: 16,
      decoration: BoxDecoration(
        color: reached ? context.soma.primary : context.soma.border,
        shape: BoxShape.circle,
      ),
      // A completed step carries a checkmark, not just colour, so progress is
      // legible without relying on the green fill alone.
      child: completed
          ? Icon(Icons.check, size: 10, color: context.soma.onPrimary)
          : null,
    );
  }
}

class _TimelineConnector extends StatelessWidget {
  const _TimelineConnector({required this.fill});

  final double fill;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 3,
      margin: const EdgeInsets.symmetric(horizontal: 2),
      decoration: BoxDecoration(
        color: context.soma.border,
        borderRadius: BorderRadius.circular(2),
      ),
      child: FractionallySizedBox(
        alignment: Alignment.centerLeft,
        widthFactor: fill,
        child: Container(
          decoration: BoxDecoration(
            color: context.soma.primary,
            borderRadius: BorderRadius.circular(2),
          ),
        ),
      ),
    );
  }
}
