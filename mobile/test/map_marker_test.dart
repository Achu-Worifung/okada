// The marks on the map are the one part of the UI that leaves Flutter as
// pixels: they're painted once into bitmaps and handed to the SDK, so nothing
// about them repaints on its own. These assert what the painting owes — the
// scheme, the density, and the rule that red is never a mark.
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:soma/core/theme/palette.dart';
import 'package:soma/shared/widgets/map_marker_icons.dart';

Uint8List _bytesOf(BitmapDescriptor icon) =>
    (icon as BytesMapBitmap).byteData;

double _ratioOf(BitmapDescriptor icon) =>
    (icon as BytesMapBitmap).imagePixelRatio;

/// One pixel out of a painted mark, as a [Color].
Future<Color> _pixel(BitmapDescriptor icon, int x, int y) async {
  final codec = await ui.instantiateImageCodec(_bytesOf(icon));
  final image = (await codec.getNextFrame()).image;
  final data = await image.toByteData(format: ui.ImageByteFormat.rawRgba);
  final offset = (y * image.width + x) * 4;
  final rgba = data!.buffer.asUint8List();
  image.dispose();
  codec.dispose();
  return Color.fromARGB(
    rgba[offset + 3],
    rgba[offset],
    rgba[offset + 1],
    rgba[offset + 2],
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('a mark hangs from the part of it that touches the ground', () {
    // Get this wrong and every pin points at somewhere the package isn't.
    expect(
      SomaMapIcons.anchorOf(SomaMapMark.destination),
      const Offset(0.5, 1.0),
      reason: 'the pin is planted at its tip',
    );
    expect(
      SomaMapIcons.anchorOf(SomaMapMark.origin),
      const Offset(0.5, 0.5),
      reason: 'the dot sits on its own centre',
    );
  });

  test('the marks are painted at the display density', () async {
    // A bitmap marker painted at 1x is the blurriest thing on a sharp map, and
    // it's the thing the user is looking for.
    final icons = await SomaMapIcons.paint(SomaPalette.light, 3.0);
    expect(_ratioOf(icons.origin), 3.0);
    expect(_ratioOf(icons.destination), 3.0);
    expect(_ratioOf(icons.rider), 3.0);
  });

  test('the marks are told apart by shape, not only by colour', () async {
    // Daylight, colour-blindness, a 4-inch screen at arm's length on a moving
    // okada: colour is the first thing to go, so the three marks have to be
    // three drawings.
    final icons = await SomaMapIcons.paint(SomaPalette.light, 1.0);
    expect(_bytesOf(icons.origin), isNot(_bytesOf(icons.destination)));
    expect(_bytesOf(icons.origin), isNot(_bytesOf(icons.rider)));
    expect(_bytesOf(icons.destination), isNot(_bytesOf(icons.rider)));
  });

  test('the marks repaint into the scheme', () async {
    final light = await SomaMapIcons.paint(SomaPalette.light, 1.0);
    final dark = await SomaMapIcons.paint(SomaPalette.dark, 1.0);
    expect(_bytesOf(light.origin), isNot(_bytesOf(dark.origin)));
    expect(_bytesOf(light.destination), isNot(_bytesOf(dark.destination)));
    expect(_bytesOf(light.rider), isNot(_bytesOf(dark.rider)));
  });

  group('the marks are drawn out of the palette', () {
    for (final (name, palette) in [
      ('light', SomaPalette.light),
      ('dark', SomaPalette.dark),
    ]) {
      test('$name: the endpoints are ink, and never the danger red', () async {
        // The stock SDK teardrop is red, which in this app means destructive or
        // failed. A drop-off is neither. Ink is also the token that flips with
        // the scheme, so the endpoints stay legible on both maps for free.
        final icons = await SomaMapIcons.paint(palette, 1.0);

        expect(await _pixel(icons.destination, 14, 4), palette.ink);
        expect(await _pixel(icons.destination, 14, 10), palette.surface);
        expect(await _pixel(icons.origin, 13, 7), palette.ink);
        expect(await _pixel(icons.origin, 13, 13), palette.surface);

        expect(await _pixel(icons.destination, 14, 4), isNot(palette.danger));
        expect(await _pixel(icons.origin, 13, 7), isNot(palette.danger));
      });

      test('$name: the rider is the only green thing on the map', () async {
        // Signal Green means live, and the rider is the only mark that moves.
        // The collar is the scheme's own backdrop, so on the dark map it reads
        // as a dark collar rather than a headlight.
        final icons = await SomaMapIcons.paint(palette, 1.0);
        expect(await _pixel(icons.rider, 20, 20), palette.primary);
        expect(await _pixel(icons.rider, 20, 8), palette.bgSoft);
        expect(await _pixel(icons.origin, 13, 7), isNot(palette.primary));
        expect(await _pixel(icons.destination, 14, 4), isNot(palette.primary));
      });
    }
  });
}
