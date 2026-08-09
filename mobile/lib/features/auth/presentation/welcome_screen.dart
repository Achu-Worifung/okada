import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/okada_mark.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/secondary_link.dart';
import '../../../core/theme/palette.dart';
import '../../rider/presentation/rider_intent_controller.dart';

/// Screen 01 — brand and value proposition. Two doors into the same phone
/// sign-in (which handles sign-up and log-in alike), told apart by the intent
/// each one records rather than by where it navigates.
class WelcomeScreen extends ConsumerWidget {
  const WelcomeScreen({super.key});

  /// Both CTAs write the flag before leaving, including the sender one — a
  /// user who taps "Become a rider", backs out, and then taps "Get started"
  /// has changed their mind, and a stale flag would meet them with the rider
  /// intro after sign-in.
  Future<void> _go(
    BuildContext context,
    WidgetRef ref, {
    required bool rider,
  }) async {
    final intent = ref.read(riderIntentProvider.notifier);
    rider ? await intent.declare() : await intent.clear();
    if (context.mounted) context.push('/phone');
  }

  /// A gap that grows with the type it separates, clamped so it can't run away.
  ///
  /// Fixed gaps are tuned at 100% and quietly invert above ~140%: at 200% the
  /// display is 60px tall with 12dp under it, which is optically zero, so the
  /// headline and its body fuse into one block while the 26dp *between* groups
  /// stops reading as larger. Only type-adjacent gaps take this — spacing
  /// between objects (the masthead, the button and its link) stays fixed,
  /// because those don't grow.
  static double _typeGap(BuildContext context, double base) =>
      MediaQuery.textScalerOf(context).clamp(maxScaleFactor: 1.6).scale(base);

  /// See the call site: a break that holds while the designed one still fits,
  /// and gets out of the way once the system font outgrows it.
  static String _headline(BuildContext context) =>
      MediaQuery.textScalerOf(context).scale(30) > 40
      ? 'Send anything, across town.'
      : 'Send anything,\nacross town.';

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Scaffold(
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: constraints.maxHeight),
              child: IntrinsicHeight(
                child: Padding(
                  // `somaGutter`, not a bare 26: nothing in this app capped its
                  // measure, and on a folded-open inner display the body ran to
                  // ~98 characters a line — well past the 65–75 that stays
                  // scannable — while the aspect-ratio hero inflated to nearly
                  // 500dp tall. The helper returns the phone gutter below
                  // tablet widths and centres the column above them, so both
                  // problems are solved by the same number.
                  padding: EdgeInsets.fromLTRB(
                    somaGutter(context),
                    12,
                    somaGutter(context),
                    SomaSpacing.screenPadding,
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const _Masthead(),
                      const SizedBox(height: SomaSpacing.xxl),
                      const _RouteHero(),
                      // Bound to the headline rather than floating between
                      // two equal 26s: the hero *is* the headline, told in a
                      // different medium, so it sits closer to the words it
                      // illustrates than to the masthead above it.
                      SizedBox(height: _typeGap(context, SomaSpacing.lg)),
                      Text(
                        // Flutter has no `text-wrap: balance`, and this
                        // headline needs it. Left to wrap naturally the
                        // line is long enough to take "across" but not
                        // "town.", so a 412dp phone orphans one five-letter
                        // word under a full line. Hard-wrapped, it was
                        // tuned to exactly one width and soft-wrapped
                        // *inside its own break* at 200%, shipping four
                        // ragged lines.
                        //
                        // So the break is conditional — the same thing a
                        // responsive `<br>` does on the web. Up to ~133%
                        // the two designed lines fit and are used; above
                        // it, the break is dropped and the measure takes
                        // over, which is the right answer once the type is
                        // that big.
                        _headline(context),
                        style: context.text.display,
                      ),
                      SizedBox(height: _typeGap(context, 12)),
                      Text(
                        'Book an okada rider in seconds, then watch your '
                        'package move in real time.',
                        style: context.text.body,
                      ),
                      const SizedBox(height: SomaSpacing.xl),
                      // The screen sold speed three times and safety not at
                      // all, on a product whose own brief names handing a
                      // stranger your parcel as the core anxiety. These
                      // lines are the answer, and they live in the band
                      // that used to be empty.
                      //
                      // Both are answers to *can I trust this*. A third line
                      // about payment methods used to sit here and was the
                      // odd one out — a convenience fact standing in a trust
                      // group, and a detail the sender meets again at
                      // Confirm & pay, where it's actually a decision.
                      const _Proof(
                        icon: Icons.verified_user_outlined,
                        text:
                            'Every rider is ID-verified before their '
                            'first job.',
                      ),
                      const _Proof(
                        icon: Icons.location_searching,
                        text: 'Watch your package move, the whole way.',
                        last: true,
                      ),
                      // A floor under the slack, then the slack. `Spacer`
                      // alone has no minimum: on a 320dp phone, and on any
                      // phone at ~150% font, it collapsed to 0 and welded
                      // the button onto the paragraph — tighter than the
                      // gap *inside* the headline group, so the grouping
                      // read backwards exactly when it mattered most.
                      const SizedBox(height: SomaSpacing.xl),
                      const Spacer(),
                      PrimaryButton(
                        label: 'Get started',
                        trailingArrow: true,
                        onPressed: () => _go(context, ref, rider: false),
                      ),
                      // 18, not 10. The Signal Glow is offset 10 with a
                      // 22 blur, so its tail reached ~32dp below the
                      // button and the link sat inside it — the app's one
                      // shadow marks the primary action, and bleeding it
                      // onto the secondary one undoes the point of having
                      // exactly one.
                      const SizedBox(height: SomaSpacing.lg),
                      SecondaryLink(
                        label: 'Ready to earn? Become a rider',
                        onTap: () => _go(context, ref, rider: true),
                        child: Text.rich(
                          TextSpan(
                            text: 'Ready to earn? ',
                            style: context.text.label.copyWith(
                              color: context.soma.textSecondary,
                              fontWeight: FontWeight.w500,
                            ),
                            children: [
                              TextSpan(
                                text: 'Become a rider',
                                style: context.text.label,
                              ),
                              WidgetSpan(
                                alignment: PlaceholderAlignment.middle,
                                child: Padding(
                                  padding: const EdgeInsets.only(left: 4),
                                  child: Icon(
                                    Icons.arrow_forward,
                                    size: 16,
                                    color: context.soma.ink,
                                  ),
                                ),
                              ),
                            ],
                          ),
                          textAlign: TextAlign.center,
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

/// Mark plus wordmark.
///
/// The mark scales with the system font so the lockup stays a lockup: at 200%
/// the wordmark doubled while a fixed 30dp mark stayed put, and the pair
/// stopped reading as one object. The wordmark is [Flexible] because at that
/// size it was ~19dp from a hard overflow on a 320dp phone with nothing behind
/// it — no wrap, no ellipsis.
class _Masthead extends StatelessWidget {
  const _Masthead();

  @override
  Widget build(BuildContext context) {
    final scaler = MediaQuery.textScalerOf(context).clamp(maxScaleFactor: 1.5);
    final box = scaler.scale(30);

    return Row(
      children: [
        Container(
          width: box,
          height: box,
          decoration: BoxDecoration(
            color: context.soma.primary,
            borderRadius: BorderRadius.circular(box * 0.3),
          ),
          child: Center(
            child: OkadaMark(
              color: context.soma.onPrimary,
              size: scaler.scale(17),
            ),
          ),
        ),
        const SizedBox(width: SomaSpacing.sm),
        Flexible(
          child: Text(
            'OkadaDrop',
            style: context.text.h2,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ),
      ],
    );
  }
}

/// One reassurance line. The app's place-tile vocabulary — 38dp soft chip,
/// slate glyph, label text — with no subtitle, because each of these is one
/// fact and a caption under it would pad the screen rather than fill it.
class _Proof extends StatelessWidget {
  const _Proof({required this.icon, required this.text, this.last = false});

  final IconData icon;
  final String text;
  final bool last;

  @override
  Widget build(BuildContext context) {
    final soma = context.soma;
    return Padding(
      padding: EdgeInsets.only(bottom: last ? 0 : SomaSpacing.md),
      child: Row(
        // Top-aligned so a line that wraps doesn't drag the chip off the text's
        // first line.
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 38,
            height: 38,
            decoration: BoxDecoration(
              // See place_tile.dart: `bgSoft` is the scheme's own backdrop and
              // disappears in dark. This is the one-step-up token.
              color: soma.surfaceRaised,
              shape: BoxShape.circle,
            ),
            child: Icon(icon, size: 18, color: soma.textSlate),
          ),
          const SizedBox(width: SomaSpacing.md),
          Expanded(
            child: Padding(
              // Optical: sits the first line on the chip's centre rather than
              // its top edge.
              padding: const EdgeInsets.only(top: 9),
              child: Text(text, style: context.text.label),
            ),
          ),
        ],
      ),
    );
  }
}

/// The welcome hero: a stylised map in the tertiary map tones with a Signal
/// Green route that draws itself from pickup to destination — the product's
/// promise ("your package, moving, live") told in one image.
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
      // Without this the 1.1s draw-in dirties paint all the way up to the
      // nearest ancestor boundary, which is the whole route.
      child: RepaintBoundary(
        child: DecoratedBox(
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
            // The illustration is `mapBase` against a white canvas — about a 6%
            // luminance step, the faintest separation in the palette, on the
            // screen with the strictest daylight requirement. DESIGN.md allows
            // a hairline *or* a tonal shift; this leaned on the weaker one
            // alone. The border also makes the hero a member of the system's
            // surface vocabulary rather than a floating picture.
            border: Border.all(color: context.soma.border, width: 1.5),
          ),
          child: ClipRRect(
            // Was 22, the only invented radius on the screen and in no token.
            borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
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

    // City blocks — sparse rounded rects in the two darker map tones. They
    // start outside the frame and run past it on purpose: it reads as a
    // cropped window onto a city rather than a diagram of one.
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

    // The route runs upper-left to lower-right, so the drawing motion ends
    // pointing *into* the headline underneath instead of off the top-right
    // corner and out of the frame. The strongest directional cue on the screen
    // should hand the eye to the copy, not eject it.
    final start = Offset(0.14 * w, 0.26 * h);
    final end = Offset(0.80 * w, 0.72 * h);
    final route = Path()
      ..moveTo(start.dx, start.dy)
      ..cubicTo(
        0.38 * w,
        0.18 * h, //
        0.52 * w,
        0.88 * h,
        end.dx,
        end.dy,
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

    _drawOrigin(canvas, start);
    // Scales in as the route arrives.
    final pinScale = ((progress - 0.75) / 0.25).clamp(0.0, 1.0);
    if (pinScale > 0) _drawPin(canvas, end, pinScale);
  }

  /// Origin: a flat ink ring with a surface core, planted on the ground.
  ///
  /// Ink, not green, and this is the whole point of the change. `map_marker_
  /// icons.dart` paints origin and destination in ink and reserves green for
  /// the rider — "the only mark that moves and the only one that is ever
  /// green". This illustration had all three marks green, so the first map a
  /// user ever sees taught the opposite of the one they'll be watching their
  /// delivery on. Now the drawn route is the only green thing here, which also
  /// makes the animation read as *the green thing moving*, exactly as it will
  /// live. The ink flips with the scheme, so both maps get it for free.
  void _drawOrigin(Canvas canvas, Offset at) {
    canvas.drawCircle(at, 10, Paint()..color = palette.ink);
    canvas.drawCircle(at, 4.4, Paint()..color = palette.surface);
  }

  /// Destination: an ink pin planted at its tip, the same shape the live map
  /// draws. The stem's edges are the tangents from the tip to the head, so the
  /// two meet in a curve rather than a triangle stuck onto a circle.
  void _drawPin(Canvas canvas, Offset tip, double scale) {
    final radius = 11.0 * scale;
    final head = Offset(tip.dx, tip.dy - 28 * scale);
    final distance = tip.dy - head.dy;
    if (distance <= radius) return;

    final tangent = math.acos(radius / distance);
    final path = Path()
      ..arcTo(
        Rect.fromCircle(center: head, radius: radius),
        math.pi / 2 - tangent,
        -(2 * math.pi - 2 * tangent),
        true,
      )
      ..lineTo(tip.dx, tip.dy)
      ..close();

    canvas.drawPath(path, Paint()..color = palette.ink);
    canvas.drawCircle(head, 4.4 * scale, Paint()..color = palette.surface);
  }

  @override
  bool shouldRepaint(_RouteHeroPainter oldDelegate) =>
      oldDelegate.progress != progress || oldDelegate.palette != palette;
}
