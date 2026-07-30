// The map arrives with chrome of its own — a recenter button the SDK draws in
// its own white circle, unstyleable and unaware of the scheme. These assert that
// the app draws that control itself, and that the tiles underneath it follow the
// theme rather than the SDK's defaults.
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:soma/core/location/location_service.dart';
import 'package:soma/core/providers/providers.dart';
import 'package:soma/core/theme/app_theme.dart';
import 'package:soma/core/theme/palette.dart';
import 'package:soma/shared/widgets/soma_map.dart';

/// Location denied, or a GPS that never answers — the case the button has to
/// have something to say about.
class _StubLocation extends LocationService {
  _StubLocation({this.result});

  final LatLng? result;
  final Completer<void> gate = Completer<void>();
  bool held = false;

  @override
  Future<LatLng?> currentLocation() async {
    if (held) await gate.future;
    return result;
  }
}

const _recenter = 'Recenter the map on my location';

void main() {
  Widget harness({
    required Brightness brightness,
    LocationService? location,
    bool interactive = true,
  }) =>
      ProviderScope(
        overrides: [
          if (location != null)
            locationServiceProvider.overrideWithValue(location),
        ],
        child: MaterialApp(
          theme: SomaTheme.light(),
          darkTheme: SomaTheme.dark(),
          themeMode:
              brightness == Brightness.dark ? ThemeMode.dark : ThemeMode.light,
          home: Scaffold(body: SomaMap(interactive: interactive)),
        ),
      );

  testWidgets('the SDK draws no chrome of its own', (tester) async {
    await tester.pumpWidget(harness(brightness: Brightness.dark));
    final map = tester.widget<GoogleMap>(find.byType(GoogleMap));
    expect(
      map.myLocationButtonEnabled,
      isFalse,
      reason: "the SDK's white circle is replaced, not layered under ours",
    );
    // The blue dot stays: it's the OS's own signifier for "you are here", and
    // reinventing it would be worse than letting it be blue.
    expect(map.myLocationEnabled, isTrue);
    expect(find.bySemanticsLabel(_recenter), findsOneWidget);
  });

  testWidgets('the tiles are styled in dark and stock in light',
      (tester) async {
    await tester.pumpWidget(harness(brightness: Brightness.dark));
    expect(tester.widget<GoogleMap>(find.byType(GoogleMap)).style, isNotNull);

    await tester.pumpWidget(harness(brightness: Brightness.light));
    await tester.pumpAndSettle();
    expect(tester.widget<GoogleMap>(find.byType(GoogleMap)).style, isNull);
  });

  testWidgets('a map nobody can pan offers nothing to recenter',
      (tester) async {
    await tester.pumpWidget(
      harness(brightness: Brightness.light, interactive: false),
    );
    expect(find.bySemanticsLabel(_recenter), findsNothing);
  });

  testWidgets('the control follows the scheme', (tester) async {
    for (final brightness in [Brightness.light, Brightness.dark]) {
      await tester.pumpWidget(harness(brightness: brightness));
      await tester.pumpAndSettle();
      final glyph = tester.widget<Icon>(find.byIcon(Icons.my_location));
      final palette = brightness == Brightness.dark
          ? SomaPalette.dark
          : SomaPalette.light;
      expect(glyph.color, palette.ink, reason: '$brightness');
    }
  });

  testWidgets('the control is big enough to hit on a moving okada',
      (tester) async {
    await tester.pumpWidget(harness(brightness: Brightness.light));
    // The whole control, not the glyph inside it — the glyph is 21dp and a
    // 21dp tap target is the bug this guards against.
    final size = tester.getSize(find.bySemanticsLabel(_recenter));
    expect(size, const Size(48, 48), reason: "Material's 48dp minimum");
  });

  testWidgets('it says why nothing happened when the location is denied',
      (tester) async {
    await tester.pumpWidget(
      harness(brightness: Brightness.dark, location: _StubLocation()),
    );
    await tester.tap(find.bySemanticsLabel(_recenter));
    await tester.pumpAndSettle();
    expect(
      find.text(
        "Couldn't get your location. Turn on location access and try again.",
      ),
      findsOneWidget,
    );
  });

  testWidgets('it says nothing at all when it works', (tester) async {
    // The counterpart to the message above: a control that reports success is
    // a control that interrupts you for no reason.
    await tester.pumpWidget(
      harness(
        brightness: Brightness.dark,
        location: _StubLocation(result: const LatLng(5.6037, -0.1870)),
      ),
    );
    await tester.tap(find.bySemanticsLabel(_recenter));
    await tester.pumpAndSettle();
    expect(find.byType(SnackBar), findsNothing);
    expect(find.byIcon(Icons.my_location), findsOneWidget);
  });

  testWidgets('it shows the wait while a cold GPS answers', (tester) async {
    final location = _StubLocation()..held = true;
    await tester.pumpWidget(
      harness(brightness: Brightness.dark, location: location),
    );

    await tester.tap(find.bySemanticsLabel(_recenter));
    await tester.pump();
    expect(
      find.byType(CircularProgressIndicator),
      findsOneWidget,
      reason: 'the tap landed even though the camera has not moved yet',
    );
    expect(find.byIcon(Icons.my_location), findsNothing);

    location.gate.complete();
    await tester.pumpAndSettle();
    expect(find.byIcon(Icons.my_location), findsOneWidget);
  });
}
