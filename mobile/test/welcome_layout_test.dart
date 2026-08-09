// Spatial invariants for the two screens that open the app.
//
// These pin the things that were wrong and are easy to make wrong again: a
// `Spacer` with no floor, a headline hard-wrapped for one width, and a column
// with no cap on its measure. All three look fine on the phone you happen to
// be testing on and break on the next one, which is exactly the class of bug
// that needs a test rather than an eye.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show FontLoader, rootBundle;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:soma/core/providers/providers.dart';
import 'package:soma/core/storage/rider_intent_storage.dart';
import 'package:soma/core/theme/app_theme.dart';
import 'package:soma/core/theme/spacing.dart';
import 'package:soma/features/auth/domain/auth_entities.dart';
import 'package:soma/features/auth/presentation/auth_controller.dart';
import 'package:soma/features/auth/presentation/welcome_screen.dart';
import 'package:soma/features/rider/presentation/rider_start_screen.dart';
import 'package:soma/features/support/domain/legal_content.dart';
import 'package:soma/shared/widgets/primary_button.dart';
import 'package:soma/shared/widgets/secondary_link.dart';

const _body =
    'Book an okada rider in seconds, then watch your package move in real time.';
const _lastProof = 'Pay cash or Mobile Money on delivery.';

class _Store implements RiderIntentStorage {
  bool pending = true;
  @override
  Future<bool> isPending() async => pending;
  @override
  Future<void> markPending() async => pending = true;
  @override
  Future<void> clear() async => pending = false;
}

class _Auth extends AuthController {
  @override
  AuthState build() => AuthState(
    user: const AppUser(
      id: 'u1',
      phone: '+233240000000',
      role: UserRole.sender,
      name: 'Kofi',
      termsAcceptedVersion: termsVersion,
    ),
  );
}

Future<void> loadSomaFont() async {
  final loader = FontLoader('HankenGrotesk');
  for (final w in ['Regular', 'Medium', 'SemiBold', 'Bold', 'ExtraBold']) {
    loader.addFont(rootBundle.load('assets/fonts/HankenGrotesk-$w.ttf'));
  }
  await loader.load();
}

void main() {
  setUpAll(loadSomaFont);

  Future<void> pump(
    WidgetTester tester, {
    required Widget screen,
    required Size size,
    double textScale = 1.0,
  }) async {
    await tester.binding.setSurfaceSize(size);
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final router = GoRouter(
      initialLocation: '/',
      routes: [
        GoRoute(path: '/', builder: (_, __) => screen),
        GoRoute(path: '/phone', builder: (_, __) => const SizedBox()),
        GoRoute(
          path: '/rider/verification',
          builder: (_, __) => const SizedBox(),
        ),
      ],
    );
    addTearDown(router.dispose);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          authControllerProvider.overrideWith(_Auth.new),
          riderIntentStorageProvider.overrideWithValue(_Store()),
        ],
        child: MediaQuery(
          data: MediaQueryData(
            size: size,
            textScaler: TextScaler.linear(textScale),
          ),
          child: MaterialApp.router(
            theme: SomaTheme.light(),
            routerConfig: router,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  String headlineOf(WidgetTester tester) => tester
      .widget<Text>(
        find.byWidgetPredicate(
          (w) => w is Text && (w.data?.startsWith('Send anything') ?? false),
        ),
      )
      .data!;

  group('the welcome screen', () {
    testWidgets('says something about safety, not only about speed', (
      tester,
    ) async {
      // The screen sold speed three times and trust zero times, on a product
      // whose brief names handing a stranger your parcel as the core anxiety.
      await pump(
        tester,
        screen: const WelcomeScreen(),
        size: const Size(412, 915),
      );
      expect(find.textContaining('ID-verified'), findsOneWidget);
      expect(find.textContaining('Watch your package move'), findsOneWidget);
      expect(find.text(_lastProof), findsOneWidget);
    });

    testWidgets('keeps its designed line break while the break still fits', (
      tester,
    ) async {
      await pump(
        tester,
        screen: const WelcomeScreen(),
        size: const Size(412, 915),
      );
      expect(headlineOf(tester), contains('\n'));
    });

    testWidgets('drops the break once the system font outgrows it', (
      tester,
    ) async {
      // Hard-wrapped copy soft-wraps *inside its own break* at large scale and
      // ships four ragged lines. Above ~133% the measure takes over instead.
      await pump(
        tester,
        screen: const WelcomeScreen(),
        size: const Size(412, 915),
        textScale: 2.0,
      );
      expect(headlineOf(tester), isNot(contains('\n')));
    });

    testWidgets('never lets the CTA weld itself to the content above it', (
      tester,
    ) async {
      // `Spacer` has no minimum. On a 320dp phone every bit of slack was gone
      // and the button sat flush against the paragraph — tighter than the gap
      // *inside* the headline group, so the grouping read backwards exactly
      // where the screen was most cramped.
      for (final size in [const Size(320, 568), const Size(360, 800)]) {
        await pump(tester, screen: const WelcomeScreen(), size: size);
        final gap =
            tester.getRect(find.byType(PrimaryButton)).top -
            tester.getRect(find.text(_lastProof)).bottom;
        expect(
          gap,
          greaterThanOrEqualTo(SomaSpacing.xl),
          reason: 'content-to-CTA gap collapsed at $size',
        );
      }
    });

    testWidgets('keeps the secondary link out of the Signal Glow', (
      tester,
    ) async {
      // The glow is offset 10 with a 22 blur, so its tail runs ~32dp below the
      // button. The app spends its only shadow marking the primary action;
      // letting it bleed onto the secondary one wastes the scarcity.
      await pump(
        tester,
        screen: const WelcomeScreen(),
        size: const Size(412, 915),
      );
      final gap =
          tester.getRect(find.byType(SecondaryLink)).top -
          tester.getRect(find.byType(PrimaryButton)).bottom;
      expect(gap, greaterThanOrEqualTo(SomaSpacing.lg));
    });

    testWidgets('holds its reading measure on a foldable', (tester) async {
      // Uncapped, the body ran ~98 characters a line on an inner display and
      // the aspect-ratio hero inflated toward 500dp tall.
      await pump(
        tester,
        screen: const WelcomeScreen(),
        size: const Size(841, 701),
      );
      expect(
        tester.getSize(find.text(_body)).width,
        lessThanOrEqualTo(SomaSpacing.maxTextColumn),
      );
    });

    testWidgets('survives a small phone and 200% font without overflowing', (
      tester,
    ) async {
      await pump(
        tester,
        screen: const WelcomeScreen(),
        size: const Size(320, 568),
      );
      expect(tester.takeException(), isNull);

      await pump(
        tester,
        screen: const WelcomeScreen(),
        size: const Size(360, 800),
        textScale: 2.0,
      );
      expect(tester.takeException(), isNull);
    });
  });

  group('the rider intro', () {
    testWidgets('groups the checklist tighter than it separates it', (
      tester,
    ) async {
      // Symmetric padding put 28dp between rows against ~39dp of row content —
      // four documents that are one set reading as four separate statements.
      await pump(
        tester,
        screen: const RiderStartScreen(),
        size: const Size(412, 915),
      );
      // Measure from one row's *hint* to the next row's title. A title's own
      // bottom has the hint line beneath it, which is inside the row rather
      // than between rows — the distance to look at is the one the eye uses to
      // decide where one item stops.
      final firstTitle = tester.getRect(find.text('Ghana Card'));
      final firstHint = tester.getRect(
        find.text('Front of your national ID card'),
      );
      final secondTitle = tester.getRect(find.text("Rider's licence"));
      final betweenRows = secondTitle.top - firstHint.bottom;
      final beforeList =
          firstTitle.top -
          tester.getRect(find.textContaining('Four documents')).bottom;
      expect(
        beforeList,
        greaterThan(betweenRows * 1.6),
        reason:
            'the list must separate from the paragraph more than it '
            'separates its own rows',
      );
    });

    testWidgets('never lets the CTA weld itself to the content above it', (
      tester,
    ) async {
      for (final size in [const Size(320, 568), const Size(412, 915)]) {
        await pump(tester, screen: const RiderStartScreen(), size: size);
        final gap =
            tester.getRect(find.byType(PrimaryButton)).top -
            tester
                .getRect(find.textContaining('Senders never see your'))
                .bottom;
        expect(
          gap,
          greaterThanOrEqualTo(SomaSpacing.xl),
          reason: 'content-to-CTA gap collapsed at $size',
        );
      }
    });

    testWidgets('survives a small phone and 200% font without overflowing', (
      tester,
    ) async {
      await pump(
        tester,
        screen: const RiderStartScreen(),
        size: const Size(320, 568),
      );
      expect(tester.takeException(), isNull);

      await pump(
        tester,
        screen: const RiderStartScreen(),
        size: const Size(360, 800),
        textScale: 2.0,
      );
      expect(tester.takeException(), isNull);
    });
  });
}
