import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../core/theme/palette.dart';

/// What a point on the map *is*, rather than what colour it should be.
///
/// The pickup is an origin on the sender's map and on the rider's leg *from* the
/// pickup — but on the leg *to* it, the pickup is the target, and the rider's
/// own position is the origin (the SDK's blue dot). So the two marks are a role
/// a caller assigns, not a fixed slot.
enum SomaMapMark {
  /// Where this leg starts — a flat dot planted on the ground.
  origin,

  /// Where this leg ends — a pin with a stem.
  destination,

  /// A store the customer can open and browse — a pin carrying a shop glyph, so
  /// it reads as a place to go rather than a delivery endpoint.
  store,
}

/// The map's marks, painted from the palette instead of taken from the SDK.
///
/// The stock `defaultMarkerWithHue` teardrops don't move with the scheme, and
/// their hues aren't ours: a red drop-off pin puts the app's danger colour on a
/// point that is neither destructive nor an error, which is the one thing
/// DESIGN.md says red may never be.
///
/// So the marks carry their meaning in **shape**, and colour only reinforces it:
///
/// - **origin** — a flat ink ring with a surface core. Sits on the ground.
/// - **destination** — an ink pin on a stem, planted at its tip.
/// - **rider** — the one green mark, and the only one that moves. Green means
///   live here exactly as it does everywhere else in the app; keeping the two
///   static endpoints neutral is what leaves it room to read.
///
/// Never colour alone, so the three stay apart for a colour-blind user and in
/// direct sunlight: three shapes, and the only fill that is ever green is the
/// one that is actually moving.
@immutable
class SomaMapIcons {
  const SomaMapIcons({
    required this.origin,
    required this.destination,
    required this.store,
    required this.rider,
  });

  final BitmapDescriptor origin;
  final BitmapDescriptor destination;
  final BitmapDescriptor store;
  final BitmapDescriptor rider;

  BitmapDescriptor of(SomaMapMark mark) => switch (mark) {
        SomaMapMark.origin => origin,
        SomaMapMark.destination => destination,
        SomaMapMark.store => store,
      };

  /// Where a mark's art meets the point it marks: the dot sits on its centre,
  /// the pins hang from their tip.
  static Offset anchorOf(SomaMapMark mark) => switch (mark) {
        SomaMapMark.origin => const Offset(0.5, 0.5),
        SomaMapMark.destination => const Offset(0.5, 1.0),
        SomaMapMark.store => const Offset(0.5, 1.0),
      };

  /// Paints the set for [palette] at [pixelRatio].
  ///
  /// [pixelRatio] is the device's, not a constant: a bitmap marker is handed to
  /// the SDK as pixels, so painting at 1x leaves the one thing the user is
  /// looking for as the blurriest thing on a sharp map.
  static Future<SomaMapIcons> paint(
    SomaPalette palette,
    double pixelRatio,
  ) async {
    final results = await Future.wait([
      _bitmap(const Size(26, 26), pixelRatio, (c) => _drawOrigin(c, palette)),
      _bitmap(const Size(28, 36), pixelRatio, (c) => _drawPin(c, palette)),
      _bitmap(const Size(34, 42), pixelRatio, (c) => _drawStore(c, palette)),
      _bitmap(const Size(40, 40), pixelRatio, (c) => _drawRider(c, palette)),
    ]);
    return SomaMapIcons(
      origin: results[0],
      destination: results[1],
      store: results[2],
      rider: results[3],
    );
  }

  /// The one shadow the marks spend, and the reason DESIGN.md's One-Shadow Rule
  /// bends here the same way it does for the floating map controls: a mark has
  /// to separate from tiles nobody designed. It does nothing on the dark map —
  /// black on near-black — where the tones do the work instead.
  static Paint get _lift => Paint()
    ..color = Colors.black.withValues(alpha: 0.18)
    ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 1.5);

  static void _drawOrigin(Canvas canvas, SomaPalette palette) {
    const center = Offset(13, 13);
    canvas.drawCircle(center.translate(0, 1), 9, _lift);
    canvas.drawCircle(center, 9, Paint()..color = palette.ink);
    canvas.drawCircle(center, 4, Paint()..color = palette.surface);
  }

  static void _drawPin(Canvas canvas, SomaPalette palette) {
    const head = Offset(14, 10);
    const tip = Offset(14, 34);
    const radius = 9.0;

    // The stem's edges are the tangents from the tip to the head, so the two
    // meet in a curve rather than a triangle stuck onto a circle.
    final distance = tip.dy - head.dy;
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

    canvas.drawPath(path.shift(const Offset(0, 1)), _lift);
    canvas.drawPath(path, Paint()..color = palette.ink);
    canvas.drawCircle(head, 3.6, Paint()..color = palette.surface);
  }

  static void _drawStore(Canvas canvas, SomaPalette palette) {
    const head = Offset(17, 14);
    const tip = Offset(17, 41);
    const radius = 12.0;

    final distance = tip.dy - head.dy;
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

    canvas.drawPath(path.shift(const Offset(0, 1)), _lift);
    canvas.drawPath(path, Paint()..color = palette.ink);

    // A shopping-bag glyph in the surface colour, so the store pin reads as a
    // place to shop rather than a delivery endpoint.
    final surface = Paint()..color = palette.surface;
    final body = RRect.fromRectAndRadius(
      Rect.fromCenter(center: head.translate(0, 1.5), width: 12, height: 11),
      const Radius.circular(2.2),
    );
    canvas.drawRRect(body, surface);
    // The bag handle: an ink arc cut over the top of the body.
    final handle = Paint()
      ..color = palette.ink
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8;
    canvas.drawArc(
      Rect.fromCircle(center: head.translate(0, -4), radius: 3.4),
      math.pi,
      math.pi,
      false,
      handle,
    );
  }

  static void _drawRider(Canvas canvas, SomaPalette palette) {
    const center = Offset(20, 20);
    canvas.drawCircle(center.translate(0, 1), 13, _lift);
    // The collar takes the scheme's own backdrop rather than a literal white:
    // on the dark map a white ring is a headlight, brighter than the green pip
    // it is meant to be framing.
    canvas.drawCircle(center, 13, Paint()..color = palette.bgSoft);
    canvas.drawCircle(center, 10, Paint()..color = palette.primary);
  }

  static Future<BitmapDescriptor> _bitmap(
    Size size,
    double pixelRatio,
    void Function(Canvas) draw,
  ) async {
    final recorder = ui.PictureRecorder();
    final canvas = Canvas(recorder)..scale(pixelRatio);
    draw(canvas);
    final image = await recorder.endRecording().toImage(
          (size.width * pixelRatio).round(),
          (size.height * pixelRatio).round(),
        );
    final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
    image.dispose();
    return BitmapDescriptor.bytes(
      bytes!.buffer.asUint8List(),
      imagePixelRatio: pixelRatio,
    );
  }
}
