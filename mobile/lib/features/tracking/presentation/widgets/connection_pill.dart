import 'package:flutter/material.dart';

import '../../../../core/theme/typography.dart';
import '../tracking_controller.dart';
import '../../../../core/theme/palette.dart';

/// Whether the tracking channel is actually live, reconnecting, or dropped.
///
/// This is the answer to the product's core anxiety — "is it stuck, or is it
/// just not moving yet?" — so it states the connection outright rather than
/// leaving the user to infer it from a map that hasn't changed. Marked as a
/// live region so a screen reader announces the change without a refocus.
class ConnectionPill extends StatelessWidget {
  const ConnectionPill({super.key, required this.connection});

  final TrackingConnection connection;

  @override
  Widget build(BuildContext context) {
    final (String label, Color fg, Color bg, Widget leading) =
        switch (connection) {
      TrackingConnection.live => (
        'Live',
        context.soma.primary,
        context.soma.primaryTint,
        LiveDot(color: context.soma.primary),
      ),
      TrackingConnection.connecting || TrackingConnection.reconnecting => (
        'Reconnecting…',
        context.soma.textSecondary,
        context.soma.surfaceRaised,
        SizedBox(
          width: 10,
          height: 10,
          child: CircularProgressIndicator(
            strokeWidth: 2,
            color: context.soma.textSecondary,
          ),
        ),
      ),
      TrackingConnection.offline => (
        'Offline · retrying',
        context.soma.danger,
        context.soma.dangerTint,
        StatusDot(context.soma.danger),
      ),
    };

    return Semantics(
      liveRegion: true,
      label: 'Tracking connection: $label',
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(999),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            leading,
            const SizedBox(width: 6),
            Text(
              label,
              style: context.text.small.copyWith(
                color: fg,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// A plain 8px dot. Also the reduced-motion form of [LiveDot].
class StatusDot extends StatelessWidget {
  const StatusDot(this.color, {super.key});

  final Color color;

  @override
  Widget build(BuildContext context) => Container(
        width: 8,
        height: 8,
        decoration: BoxDecoration(color: color, shape: BoxShape.circle),
      );
}

/// A solid dot with a slow expanding halo — the visual heartbeat that says
/// tracking is genuinely live. Falls back to a static dot under reduced motion.
class LiveDot extends StatefulWidget {
  const LiveDot({super.key, required this.color});

  final Color color;

  @override
  State<LiveDot> createState() => _LiveDotState();
}

class _LiveDotState extends State<LiveDot>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1600),
  );

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.of(context).disableAnimations;
    if (reduceMotion) {
      _c.stop();
      return StatusDot(widget.color);
    }
    if (!_c.isAnimating) _c.repeat();

    return SizedBox(
      width: 16,
      height: 16,
      child: AnimatedBuilder(
        animation: _c,
        builder: (context, child) {
          final t = _c.value;
          return Stack(
            alignment: Alignment.center,
            children: [
              Container(
                width: 8 + 8 * t,
                height: 8 + 8 * t,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: widget.color.withValues(alpha: (1 - t) * 0.35),
                ),
              ),
              child!,
            ],
          );
        },
        child: StatusDot(widget.color),
      ),
    );
  }
}
