import 'package:flutter/material.dart';

import '../../core/theme/palette.dart';
import '../../core/theme/spacing.dart';

/// Content-shaped loading placeholders.
///
/// A spinner in the middle of a content area says "something is happening"
/// and nothing else. A skeleton says what is about to arrive and roughly how
/// much of it, so the layout doesn't jump when it lands — which matters most
/// on the slow connections this app is built for, where that gap is seconds
/// rather than milliseconds.
///
/// One [SkeletonGroup] drives every [Skeleton] beneath it from a single
/// controller: a list of five cards is twenty-odd boxes, and giving each its
/// own ticker would burn frames on the low-end hardware this targets.
class SkeletonGroup extends StatefulWidget {
  const SkeletonGroup({super.key, required this.child});

  final Widget child;

  @override
  State<SkeletonGroup> createState() => _SkeletonGroupState();
}

class _SkeletonGroupState extends State<SkeletonGroup>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1100),
  );

  @override
  void initState() {
    super.initState();
    _c.repeat(reverse: true);
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.of(context).disableAnimations) {
      if (_c.isAnimating) _c.stop();
      return _ShimmerScope(t: 0, child: widget.child);
    }
    if (!_c.isAnimating) _c.repeat(reverse: true);
    return AnimatedBuilder(
      animation: _c,
      builder: (_, child) => _ShimmerScope(t: _c.value, child: child!),
      child: widget.child,
    );
  }
}

class _ShimmerScope extends InheritedWidget {
  const _ShimmerScope({required this.t, required super.child});

  /// 0 → 1 → 0: how far through the pulse the group currently is.
  final double t;

  static double of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<_ShimmerScope>()?.t ?? 0;

  @override
  bool updateShouldNotify(_ShimmerScope oldWidget) => oldWidget.t != t;
}

/// One placeholder block. Sits inside a [SkeletonGroup]; outside one it simply
/// renders flat, so a stray Skeleton is dull rather than broken.
class Skeleton extends StatelessWidget {
  const Skeleton({
    super.key,
    this.width,
    required this.height,
    this.radius = 6,
  });

  /// Null stretches to the available width.
  final double? width;
  final double height;
  final double radius;

  @override
  Widget build(BuildContext context) {
    final base = context.soma.surfaceRaised;
    final lift = context.soma.divider;
    return Container(
      width: width,
      height: height,
      decoration: BoxDecoration(
        color: Color.lerp(base, lift, _ShimmerScope.of(context)),
        borderRadius: BorderRadius.circular(radius),
      ),
    );
  }
}

/// The repeated "icon, then a title and a subtitle" row that the notification,
/// payment-method and place-suggestion lists all resolve into.
class SkeletonRows extends StatelessWidget {
  const SkeletonRows({
    super.key,
    this.count = 6,
    this.leadingSize = 40,
    this.padding = const EdgeInsets.symmetric(horizontal: 22, vertical: 14),
  });

  final int count;
  final double leadingSize;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) => SkeletonGroup(
        child: ListView.builder(
          physics: const NeverScrollableScrollPhysics(),
          padding: EdgeInsets.zero,
          itemCount: count,
          itemBuilder: (_, i) => Padding(
            padding: padding,
            child: Row(
              children: [
                Skeleton(
                  width: leadingSize,
                  height: leadingSize,
                  radius: leadingSize / 2,
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      // Widths taper down the list so it reads as varied
                      // content rather than a stack of identical bars.
                      Skeleton(width: 200.0 - (i % 3) * 28, height: 13),
                      const SizedBox(height: 9),
                      Skeleton(width: 130.0 - (i % 2) * 22, height: 11),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      );
}

/// The bordered card the activity and booking lists are made of.
class SkeletonCards extends StatelessWidget {
  const SkeletonCards({
    super.key,
    this.count = 5,
    this.padding = const EdgeInsets.fromLTRB(22, 12, 22, 24),
  });

  final int count;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) => SkeletonGroup(
        child: ListView(
          padding: padding,
          physics: const NeverScrollableScrollPhysics(),
          children: List.generate(count, (_) => const _SkeletonCard()),
        ),
      );
}

class _SkeletonCard extends StatelessWidget {
  const _SkeletonCard();

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
            border: Border.all(color: context.soma.divider, width: 1.5),
          ),
          child: const Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Skeleton(width: 88, height: 20),
                  Spacer(),
                  Skeleton(width: 64, height: 16),
                ],
              ),
              SizedBox(height: 16),
              Skeleton(width: 180, height: 12),
              SizedBox(height: 10),
              Skeleton(width: 150, height: 12),
              SizedBox(height: 16),
              Skeleton(width: 120, height: 11),
            ],
          ),
        ),
      );
}
