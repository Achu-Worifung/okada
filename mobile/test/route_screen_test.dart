import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:soma/core/network/api_exception.dart';
import 'package:soma/features/booking/domain/delivery_repository.dart';
import 'package:soma/features/booking/domain/entities.dart';
import 'package:soma/features/booking/presentation/booking_controller.dart';
import 'package:soma/features/booking/presentation/route_screen.dart';

/// Answers one fixed suggestion and resolves it to a fixed place. Every other
/// repository method is unused by this screen.
class _FakeDeliveryRepository implements DeliveryRepository {
  int resolveCalls = 0;

  /// The coordinates the last search was biased to, if any.
  double? lastLat;
  double? lastLng;

  static const suggestion = PlaceSuggestion(
    placeId: 'osm:5.622184,-0.172936:Accra Mall, Spintex Road',
    title: 'Accra Mall',
    subtitle: 'Spintex Road, Greater Accra Region',
  );

  @override
  Future<List<PlaceSuggestion>> autocomplete(
    String query, {
    double? lat,
    double? lng,
  }) async {
    lastLat = lat;
    lastLng = lng;
    return const [suggestion];
  }

  @override
  Future<GeoPlace> resolve(String placeId) async {
    resolveCalls++;
    return const GeoPlace(
      address: 'Accra Mall, Spintex Road',
      lat: 5.622184,
      lng: -0.172936,
    );
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

/// Fails every search until [healthy] is flipped, so one test can cover both
/// the failure and the recovery the retry is there to offer.
class _FlakyDeliveryRepository implements DeliveryRepository {
  bool healthy = false;

  @override
  Future<List<PlaceSuggestion>> autocomplete(
    String query, {
    double? lat,
    double? lng,
  }) async {
    if (!healthy) throw const ApiException('No connection.');
    return const [_FakeDeliveryRepository.suggestion];
  }

  @override
  Future<GeoPlace> resolve(String placeId) async => const GeoPlace(
    address: 'Accra Mall, Spintex Road',
    lat: 5.622184,
    lng: -0.172936,
  );

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  Future<ProviderContainer> pumpRouteScreen(
    WidgetTester tester,
    DeliveryRepository repo, {
    LatLng? origin,
  }) async {
    final container = ProviderContainer(
      overrides: [
        deliveryRepositoryProvider.overrideWithValue(repo),
        // The real one reads GPS, which no widget test has.
        searchOriginProvider.overrideWith((ref) async => origin),
      ],
    );
    addTearDown(container.dispose);
    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const MaterialApp(home: RouteScreen()),
      ),
    );
    await tester.pumpAndSettle();
    return container;
  }

  testWidgets(
    'suggestion is still selectable after the field loses focus (web click)',
    (tester) async {
      final repo = _FakeDeliveryRepository();
      final container = await pumpRouteScreen(tester, repo);

      await tester.enterText(find.byType(TextField).first, 'accra mall');
      await tester.pump(const Duration(milliseconds: 400)); // debounce
      await tester.pumpAndSettle();
      expect(find.text('Accra Mall'), findsOneWidget);

      // On the web, clicking a suggestion blurs the text field on mouse-DOWN,
      // before the tap is delivered. Reproduce that ordering exactly: the list
      // must survive the blur, or the row can never be clicked.
      FocusManager.instance.primaryFocus?.unfocus();
      await tester.pumpAndSettle();
      expect(
        find.text('Accra Mall'),
        findsOneWidget,
        reason: 'suggestions must not unmount when the field blurs',
      );

      await tester.tap(find.text('Accra Mall'));
      await tester.pumpAndSettle();

      // The pickup — not the destination — is what got filled in.
      expect(repo.resolveCalls, 1);
      final draft = container.read(bookingControllerProvider);
      expect(draft.pickup?.address, 'Accra Mall, Spintex Road');
      expect(draft.dropoff, isNull);
      expect(
        tester.widget<TextField>(find.byType(TextField).first).controller?.text,
        'Accra Mall, Spintex Road',
      );
    },
  );

  testWidgets('the search is biased to where the sender is', (tester) async {
    final repo = _FakeDeliveryRepository();
    await pumpRouteScreen(
      tester,
      repo,
      origin: const LatLng(33.1740602, -111.5897655),
    );

    await tester.enterText(find.byType(TextField).first, 'town hall');
    await tester.pump(const Duration(milliseconds: 400)); // debounce
    await tester.pumpAndSettle();

    // Without this the geocoder ranks globally and answers a US query with
    // town halls in Bremen and Hiroshima.
    expect(repo.lastLat, 33.1740602);
    expect(repo.lastLng, -111.5897655);
  });

  testWidgets('search still works when the device location is unavailable', (
    tester,
  ) async {
    final repo = _FakeDeliveryRepository();
    await pumpRouteScreen(tester, repo); // origin: null — permission refused

    await tester.enterText(find.byType(TextField).first, 'accra mall');
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();

    expect(repo.lastLat, isNull);
    expect(find.text('Accra Mall'), findsOneWidget);
  });

  testWidgets('a failed search is reported in place, and retrying recovers', (
    tester,
  ) async {
    final repo = _FlakyDeliveryRepository();
    await pumpRouteScreen(tester, repo);

    await tester.enterText(find.byType(TextField).first, 'accra mall');
    await tester.pump(const Duration(milliseconds: 400)); // debounce
    await tester.pumpAndSettle();

    // The whole point: a dead search must not read as "nothing matches".
    expect(find.text('No connection.'), findsOneWidget);
    expect(find.text('Accra Mall'), findsNothing);

    repo.healthy = true;
    await tester.tap(find.text('Retry'));
    await tester.pumpAndSettle();

    expect(find.text('No connection.'), findsNothing);
    expect(find.text('Accra Mall'), findsOneWidget);
  });

  testWidgets('selecting the pickup hands focus to the destination row', (
    tester,
  ) async {
    final repo = _FakeDeliveryRepository();
    final container = await pumpRouteScreen(tester, repo);

    await tester.enterText(find.byType(TextField).first, 'accra mall');
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Accra Mall'));
    await tester.pumpAndSettle();

    // Now the same click targets the destination, which is the active row.
    await tester.tap(find.text('Accra Mall'));
    await tester.pumpAndSettle();

    final draft = container.read(bookingControllerProvider);
    expect(draft.dropoff?.address, 'Accra Mall, Spintex Road');
    expect(
      tester.widget<TextField>(find.byType(TextField).last).controller?.text,
      'Accra Mall, Spintex Road',
    );
  });
}
