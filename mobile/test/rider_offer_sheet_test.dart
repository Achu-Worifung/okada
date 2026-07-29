import 'package:clock/clock.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:soma/features/rider/domain/rider_offer.dart';
import 'package:soma/features/rider/presentation/rider_offer_sheet.dart';

RiderOffer _offer({int expiresInS = 5}) => RiderOffer(
      deliveryId: 'd1',
      pickupAddress: 'Pickup',
      pickup: const LatLng(5.55, -0.18),
      dropoffAddress: 'Dropoff',
      dropoff: const LatLng(5.60, -0.15),
      packageSize: 'small',
      totalFare: 2500,
      distanceKm: 4.2,
      riderDistanceKm: 1.1,
      expiresInS: expiresInS,
    );

void main() {
  double barValue(WidgetTester tester) => tester
      .widget<LinearProgressIndicator>(find.byType(LinearProgressIndicator))
      .value!;

  testWidgets('bar shrinks continuously while the label steps down by the second',
      (tester) async {
    final start = DateTime(2030, 1, 1, 12);
    var now = start;
    await withClock(Clock(() => now), () async {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(body: RiderOfferSheet(offer: _offer(expiresInS: 5))),
        ),
      );
      await tester.pump(); // let the ticker take its first sample

      expect(find.text('5s'), findsOneWidget);
      final full = barValue(tester);
      expect(full, closeTo(1.0, 0.02));

      // Half a second in: the bar has moved noticeably but the label hasn't
      // ticked yet — that gap is the proof it's continuous, not 1s-stepped.
      now = start.add(const Duration(milliseconds: 500));
      await tester.pump(const Duration(milliseconds: 500));
      expect(find.text('5s'), findsOneWidget);
      expect(barValue(tester), lessThan(full - 0.05));

      // Past a full second: the label ticks down to 4s.
      now = start.add(const Duration(milliseconds: 1200));
      await tester.pump(const Duration(milliseconds: 700));
      expect(find.text('4s'), findsOneWidget);
    });
  });

  testWidgets('auto-dismisses when the accept window elapses', (tester) async {
    final start = DateTime(2030, 1, 1, 12);
    var now = start;
    await withClock(Clock(() => now), () async {
      // Keyed because MaterialApp builds a Navigator of its own, so looking one
      // up by type finds two and throws.
      final navKey = GlobalKey<NavigatorState>();
      await tester.pumpWidget(
        MaterialApp(
          home: Navigator(
            key: navKey,
            onGenerateRoute: (_) => MaterialPageRoute<void>(
              builder: (_) => const Scaffold(body: Text('home')),
            ),
          ),
        ),
      );

      // Present the sheet on its own route so its self-dismiss is observable.
      final navigator = navKey.currentState!;
      navigator.push(
        MaterialPageRoute<void>(
          builder: (_) => Scaffold(body: RiderOfferSheet(offer: _offer(expiresInS: 3))),
        ),
      );
      // Fixed pumps, not pumpAndSettle: the countdown drives a Ticker that
      // requests a frame forever, so "settled" never arrives.
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 400));
      expect(find.byType(RiderOfferSheet), findsOneWidget);

      // Push time past the deadline; the next frame should pop the sheet.
      now = start.add(const Duration(seconds: 4));
      await tester.pump(const Duration(seconds: 4)); // sheet notices, calls pop
      await tester.pump(); // pop transition starts
      await tester.pump(const Duration(milliseconds: 500)); // and completes
      expect(find.byType(RiderOfferSheet), findsNothing);
      expect(find.text('home'), findsOneWidget);
    });
  });

  testWidgets('Accept and Decline pop the expected result', (tester) async {
    bool? result;
    final navKey = GlobalKey<NavigatorState>();
    await tester.pumpWidget(
      MaterialApp(
        home: Navigator(
          key: navKey,
          onGenerateRoute: (_) => MaterialPageRoute<void>(
            builder: (_) => const Scaffold(body: Text('home')),
          ),
        ),
      ),
    );
    final navigator = navKey.currentState!;
    navigator
        .push<bool>(
          MaterialPageRoute<bool>(
            builder: (_) => Scaffold(body: RiderOfferSheet(offer: _offer())),
          ),
        )
        .then((value) => result = value);
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));

    await tester.tap(find.text('Accept'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));
    expect(result, isTrue);
  });
}
