import 'package:flutter/material.dart';

import '../../../../core/theme/palette.dart';
import '../../../booking/domain/entities.dart';

class StatusTimeline extends StatelessWidget {
  const StatusTimeline({super.key, required this.status});

  final DeliveryStatus status;

  static const _steps = [
    DeliveryStatus.pending,
    DeliveryStatus.accepted,
    DeliveryStatus.pickedUp,
    DeliveryStatus.inTransit,
    DeliveryStatus.delivered,
  ];

  @override
  Widget build(BuildContext context) {
    final target = _steps.indexOf(status).clamp(0, _steps.length - 1).toDouble();
    final reduceMotion = MediaQuery.of(context).disableAnimations;

    return Semantics(
      label: 'Step ${target.toInt() + 1} of ${_steps.length}',
      child: TweenAnimationBuilder<double>(
        tween: Tween<double>(end: target),
        duration: Duration(milliseconds: reduceMotion ? 1 : 400),
        curve: Curves.easeOutCubic,
        builder: (context, value, _) => Row(
          children: [
            for (var i = 0; i < _steps.length; i++) ...[
              _TimelineDot(over: value - i),
              if (i != _steps.length - 1)
                Expanded(
                  child: _TimelineConnector(fill: (value - i).clamp(0.0, 1.0)),
                ),
            ],
          ],
        ),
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

