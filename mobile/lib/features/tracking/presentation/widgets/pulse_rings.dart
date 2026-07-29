import 'package:flutter/material.dart';

class PulseRings extends StatefulWidget {
  const PulseRings({
    super.key,
    required this.active,
    required this.color,
    required this.size,
    required this.child,
  });

  final bool active;
  final Color color;
  final double size;
  final Widget child;

  @override
  State<PulseRings> createState() => _PulseRingsState();
}

class _PulseRingsState extends State<PulseRings>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 2000),
  );

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  Widget _ring(double t) {
    final scale = 1 + 0.6 * t;
    return Container(
      width: widget.size * scale,
      height: widget.size * scale,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: widget.color.withValues(alpha: (1 - t) * 0.18),
      ),
    );
  }

  /// A ring painted as a zero-footprint overlay: `Positioned.fill` keeps it from
  /// contributing to the Stack's size, and `OverflowBox` lets it grow past the
  /// icon's bounds (with the Stack's `Clip.none`) without resizing anything.
  Widget _ringOverlay(double t) => Positioned.fill(
        child: Center(
          child: OverflowBox(
            maxWidth: double.infinity,
            maxHeight: double.infinity,
            child: _ring(t),
          ),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.of(context).disableAnimations;
    final on = widget.active && !reduceMotion;
    if (!on) {
      _c.stop();
      return widget.child;
    }
    if (!_c.isAnimating) _c.repeat();

    return AnimatedBuilder(
      animation: _c,
      builder: (context, child) {
        final t = _c.value;
        // Only `child` is a non-positioned member, so the Stack's footprint stays
        // fixed at the icon's size; the rings are overlays that spill out without
        // resizing the card as they pulse.
        return Stack(
          clipBehavior: Clip.none,
          alignment: Alignment.center,
          children: [
            _ringOverlay(t),
            _ringOverlay((t + 0.5) % 1),
            child!,
          ],
        );
      },
      child: widget.child,
    );
  }
}

