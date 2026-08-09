import 'package:flutter/material.dart';

/// The OkadaDrop mark: a parcel travelling a route.
///
/// This replaces `Icons.inventory_2_outlined`, which was a Material default
/// standing in as a brand mark on the one screen whose entire job is identity.
///
/// The drawing is the product's own vocabulary rather than a generic box. A
/// round dot is where the parcel is picked up, the curve is the trip, and the
/// square is the parcel arriving — the same journey the welcome hero animates
/// and the tracking map draws live. It also obeys the rule DESIGN.md sets for
/// the map marks: the two ends are told apart by **shape**, not by colour, so
/// the mark survives colour-blindness, a 30dp app bar and Accra daylight.
///
/// Painted rather than shipped as an asset: it is three primitives, it has to
/// recolour with the scheme (it sits on a green fill in light and a lifted
/// green in dark, where the label colour flips to near-black), and an SVG or a
/// raster would be one more thing to keep in step with the palette.
class OkadaMark extends StatelessWidget {
  const OkadaMark({super.key, required this.color, this.size = 17});

  /// Takes the fill's own `on-` token at the call site — never a literal white.
  /// See DESIGN.md's On-Fill Rule.
  final Color color;
  final double size;

  @override
  Widget build(BuildContext context) {
    return SizedBox.square(
      dimension: size,
      child: CustomPaint(
        // Decorative: the wordmark beside it already carries the name, so a
        // second announcement of "OkadaDrop" is noise on a screen reader.
        painter: _MarkPainter(color),
        isComplex: false,
      ),
    );
  }
}

class _MarkPainter extends CustomPainter {
  const _MarkPainter(this.color);

  final Color color;

  /// Laid out on a 24-unit grid and scaled to whatever it is asked for, so the
  /// proportions hold at 17dp in the header and at 40dp anywhere it grows.
  static const _grid = 24.0;

  @override
  void paint(Canvas canvas, Size size) {
    final k = size.width / _grid;
    canvas.scale(k);

    final paint = Paint()
      ..color = color
      ..isAntiAlias = true;

    const origin = Offset(4.6, 18.4);
    const parcel = Offset(18.4, 6.2);

    // The trip. Stops just short of the parcel so the square reads as a square
    // rather than as a thickening of the line.
    // The control points sit wide of the chord on purpose. A gentler curve
    // renders as a plain diagonal once the mark is down at 17dp in the header,
    // and a diagonal is a swoosh, not a route.
    canvas.drawPath(
      Path()
        ..moveTo(origin.dx, origin.dy)
        ..cubicTo(11.6, 21.4, 11.4, 4.0, 16.0, 7.4),
      Paint()
        ..color = color
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.8
        ..strokeCap = StrokeCap.round
        ..isAntiAlias = true,
    );

    // Pickup: round, and a touch wider than the stroke so it reads as a
    // terminal rather than as the line's own cap.
    canvas.drawCircle(origin, 2.9, paint);

    // The parcel: square, because the two ends of a delivery must not be the
    // same shape. Cornered to match the app's rounded geometry, not a hard box.
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        Rect.fromCenter(center: parcel, width: 7.4, height: 7.4),
        const Radius.circular(2.1),
      ),
      paint,
    );
  }

  @override
  bool shouldRepaint(_MarkPainter oldDelegate) => oldDelegate.color != color;
}
