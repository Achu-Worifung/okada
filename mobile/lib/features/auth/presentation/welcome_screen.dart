import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../core/theme/palette.dart';

/// Screen 01 — brand and value proposition. One primary path ("Get started"
/// → phone sign-in, which handles both sign-up and log-in) plus a quiet
/// secondary link for would-be riders.
class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: constraints.maxHeight),
              child: IntrinsicHeight(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(26, 12, 26, 26),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Container(
                            width: 30,
                            height: 30,
                            decoration: BoxDecoration(
                              color: context.soma.primary,
                              borderRadius: BorderRadius.circular(9),
                            ),
                            child: Icon(
                              Icons.inventory_2_outlined,
                              color: context.soma.onPrimary,
                              size: 17,
                            ),
                          ),
                          const SizedBox(width: 9),
                          Text('OkadaDrop', style: context.text.h2),
                        ],
                      ),
                      const SizedBox(height: 26),
                      const _RouteHero(),
                      const SizedBox(height: 26),
                      Text(
                        'Send anything,\nacross the city.',
                        style: context.text.display,
                      ),
                      const SizedBox(height: 12),
                      Text(
                        'Book an okada rider in seconds, then watch your '
                        'package move in real time.',
                        style: context.text.body,
                      ),
                      const Spacer(),
                      PrimaryButton(
                        label: 'Get started',
                        trailingArrow: true,
                        onPressed: () => context.push('/phone'),
                      ),
                      const SizedBox(height: 18),
                      Center(
                        child: InkWell(
                          borderRadius: BorderRadius.circular(8),
                          onTap: () => context.push('/phone'),
                          child: Padding(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 8,
                              vertical: 6,
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Text(
                                  'Ready to earn? ',
                                  style: context.text.label.copyWith(
                                    color: context.soma.textSecondary,
                                    fontWeight: FontWeight.w500,
                                  ),
                                ),
                                Text('Become a rider', style: context.text.label),
                                const SizedBox(width: 4),
                                Icon(
                                  Icons.arrow_forward,
                                  size: 16,
                                  color: context.soma.ink,
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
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

/// The welcome hero: a stylised map in the tertiary map tones with a Signal
/// Green route that draws itself from pickup dot to destination pin — the
/// product's promise ("your package, moving, live") told in one image.
class _RouteHero extends StatefulWidget {
  const _RouteHero();

  @override
  State<_RouteHero> createState() => _RouteHeroState();
}

class _RouteHeroState extends State<_RouteHero>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1100),
    );
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // Honor the system "remove animations" setting: land on the finished
    // illustration instead of drawing the route in.
    if (MediaQuery.of(context).disableAnimations) {
      _controller.value = 1;
    } else if (!_controller.isAnimating && _controller.value == 0) {
      _controller.forward();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AspectRatio(
      aspectRatio: 1.6,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(22),
        child: AnimatedBuilder(
          animation: _controller,
          builder: (context, _) => CustomPaint(
            painter: _RouteHeroPainter(
              progress: Curves.easeOutQuart.transform(_controller.value),
              palette: context.soma,
            ),
            child: const SizedBox.expand(),
          ),
        ),
      ),
    );
  }
}

class _RouteHeroPainter extends CustomPainter {
  _RouteHeroPainter({required this.progress, required this.palette});

  /// A painter has no BuildContext, so the active scheme is handed in.
  final SomaPalette palette;

  /// 0 → 1: how much of the route has been drawn. The destination pin scales
  /// in over the last quarter of the drive.
  final double progress;

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;
    final paint = Paint()..color = palette.mapBase;
    canvas.drawRect(Offset.zero & size, paint);

    // City blocks — sparse rounded rects in the two darker map tones.
    void block(double x, double y, double bw, double bh, Color color) {
      canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromLTWH(x * w, y * h, bw * w, bh * h),
          const Radius.circular(10),
        ),
        Paint()..color = color,
      );
    }

    block(-0.06, -0.10, 0.30, 0.34, palette.mapBlock);
    block(0.30, -0.10, 0.22, 0.20, palette.mapPark);
    block(0.64, 0.08, 0.26, 0.26, palette.mapBlock);
    block(-0.06, 0.42, 0.20, 0.30, palette.mapPark);
    block(0.22, 0.52, 0.26, 0.34, palette.mapBlock);
    block(0.58, 0.62, 0.20, 0.28, palette.mapBlock);
    block(0.86, 0.48, 0.20, 0.30, palette.mapPark);

    // The route: pickup (bottom-left) to destination (upper-right).
    final start = Offset(0.14 * w, 0.80 * h);
    final end = Offset(0.80 * w, 0.30 * h);
    final route = Path()
      ..moveTo(start.dx, start.dy)
      ..cubicTo(
        0.38 * w, 0.86 * h, //
        0.52 * w, 0.16 * h,
        end.dx, end.dy,
      );

    final metric = route.computeMetrics().first;
    final drawn = metric.extractPath(0, metric.length * progress);
    canvas.drawPath(
      drawn,
      Paint()
        ..color = palette.primary
        ..style = PaintingStyle.stroke
        ..strokeWidth = 5
        ..strokeCap = StrokeCap.round,
    );

    // Pickup dot: green core in a white ring, present from the first frame.
    canvas.drawCircle(start, 9, Paint()..color = palette.surface);
    canvas.drawCircle(start, 5.5, Paint()..color = palette.primary);

    // Destination pin: ring on a stem, scaling in as the route arrives.
    final pinScale = ((progress - 0.75) / 0.25).clamp(0.0, 1.0);
    if (pinScale > 0) {
      final head = Offset(end.dx, end.dy - 26 * pinScale);
      canvas.drawLine(
        end,
        head,
        Paint()
          ..color = palette.primary
          ..strokeWidth = 5
          ..strokeCap = StrokeCap.round,
      );
      canvas.drawCircle(head, 13 * pinScale, Paint()..color = palette.primary);
      canvas.drawCircle(head, 5.5 * pinScale, Paint()..color = palette.mapBase);
    }
  }

  @override
  bool shouldRepaint(_RouteHeroPainter oldDelegate) =>
      oldDelegate.progress != progress || oldDelegate.palette != palette;
}
