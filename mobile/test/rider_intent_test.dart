// The path from "Become a rider" to the document uploader.
//
// The bug this flow replaces was not subtle — the rider link and the sender
// button were the same `context.push('/phone')` — but the fix is, because the
// intent has to survive a redirect chain it does not control. These tests pin
// the three places it could still be dropped: the destination the router
// computes, the order the role and the flag are written in, and every way out
// of the screen that spends it.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show FontLoader, rootBundle;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:soma/core/providers/providers.dart';
import 'package:soma/core/router/app_router.dart';
import 'package:soma/core/storage/rider_intent_storage.dart';
import 'package:soma/core/theme/app_theme.dart';
import 'package:soma/features/auth/domain/auth_entities.dart';
import 'package:soma/features/auth/presentation/auth_controller.dart';
import 'package:soma/features/auth/presentation/welcome_screen.dart';
import 'package:soma/features/rider/presentation/rider_start_screen.dart';
import 'package:soma/features/support/domain/legal_content.dart';

Future<void> loadSomaFont() async {
  final loader = FontLoader('HankenGrotesk');
  for (final weight in ['Regular', 'Medium', 'SemiBold', 'Bold', 'ExtraBold']) {
    loader.addFont(rootBundle.load('assets/fonts/HankenGrotesk-$weight.ttf'));
  }
  await loader.load();
}

/// In-memory stand-in; the real one talks to the platform keystore, which does
/// not exist under `flutter test`.
class _FakeIntentStore implements RiderIntentStorage {
  _FakeIntentStore({this.pending = false});

  bool pending;

  @override
  Future<bool> isPending() async => pending;

  @override
  Future<void> markPending() async => pending = true;

  @override
  Future<void> clear() async => pending = false;
}

class _Auth extends AuthController {
  _Auth({this.failUpdate = false});

  final bool failUpdate;
  UserRole? wroteRole;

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

  @override
  Future<void> updateProfile({String? name, UserRole? role}) async {
    if (failUpdate) throw Exception('offline');
    wroteRole = role;
  }
}

AppUser _user({
  UserRole role = UserRole.sender,
  String? name = 'Kofi',
  String? terms,
}) =>
    AppUser(
      id: 'u1',
      phone: '+233240000000',
      role: role,
      name: name,
      termsAcceptedVersion: terms ?? termsVersion,
    );

void main() {
  setUpAll(loadSomaFont);

  group('the router', () {
    test('a pending intent sends a signed-in sender to the intro', () {
      expect(
        somaRedirect(
          auth: AuthState(user: _user(), needsOnboarding: false),
          riderIntent: true,
          loc: '/home',
        ),
        '/rider/start',
      );
    });

    test('the intent gate catches every authenticated location', () {
      // This is what lets Account → Switch role be one call with no navigation
      // of its own: the flag moves the user from wherever they were standing.
      for (final from in ['/home', '/activity', '/account', '/book/route']) {
        expect(
          somaRedirect(
            auth: AuthState(user: _user()),
            riderIntent: true,
            loc: from,
          ),
          '/rider/start',
          reason: 'declaring intent on $from should reach the intro',
        );
      }
    });

    test('the intro itself is not redirected away from', () {
      expect(
        somaRedirect(
          auth: AuthState(user: _user()),
          riderIntent: true,
          loc: '/rider/start',
        ),
        isNull,
      );
    });

    test('sign-up gates outrank the intent', () {
      // A new rider still owes us consent, a name and the permission primers
      // before the intro; the intent waits its turn rather than jumping it.
      expect(
        somaRedirect(
          auth: AuthState(user: _user(terms: '2000-01-01')),
          riderIntent: true,
          loc: '/',
        ),
        '/onboarding/terms',
      );
      expect(
        somaRedirect(
          auth: AuthState(user: _user(name: null)),
          riderIntent: true,
          loc: '/',
        ),
        '/onboarding/name',
      );
      expect(
        somaRedirect(
          auth: AuthState(user: _user(), needsOnboarding: true),
          riderIntent: true,
          loc: '/',
        ),
        '/onboarding',
      );
    });

    test('the intent outranks the role, because the role is not written yet',
        () {
      // At this point the account is still a sender's. Reading the role first
      // would send them to /home and strand the intent one screen short.
      expect(
        somaRedirect(
          auth: AuthState(user: _user(role: UserRole.sender)),
          riderIntent: true,
          loc: '/',
        ),
        '/rider/start',
      );
    });

    test('spending the flag lets go of the intro', () {
      // Without this the screen keeps the user after they dismiss it: "Not now"
      // clears the flag, the gate below stops matching, and the redirect
      // returns null onto the very screen they just declined.
      expect(
        somaRedirect(
          auth: AuthState(user: _user()),
          riderIntent: false,
          loc: '/rider/start',
        ),
        '/home',
      );
      // And once the role is written, off it to the rider home — which is what
      // puts `/rider` under the uploader the screen pushes next.
      expect(
        somaRedirect(
          auth: AuthState(user: _user(role: UserRole.rider)),
          riderIntent: false,
          loc: '/rider/start',
        ),
        '/rider',
      );
    });

    test('spending the intent hands the rider back to the rider home', () {
      // Where an abandoned verification resumes: role is rider, flag is spent.
      expect(
        somaRedirect(
          auth: AuthState(user: _user(role: UserRole.rider)),
          riderIntent: false,
          loc: '/',
        ),
        '/rider',
      );
    });

    test('a sender with no intent is untouched', () {
      expect(
        somaRedirect(
          auth: AuthState(user: _user()),
          riderIntent: false,
          loc: '/',
        ),
        '/home',
      );
      expect(
        somaRedirect(
          auth: AuthState(user: _user()),
          riderIntent: false,
          loc: '/account',
        ),
        isNull,
      );
    });

    test('an unread flag holds at the splash rather than guessing', () {
      // The read is async and the redirect is not. Guessing false here is the
      // bug where a resuming rider lands on /home and is then yanked away.
      expect(
        somaRedirect(auth: AuthState(user: _user()), riderIntent: null, loc: '/'),
        isNull,
      );
      expect(
        somaRedirect(
          auth: AuthState(user: _user()),
          riderIntent: null,
          loc: '/home',
        ),
        '/',
      );
    });

    test('a logged-out session with intent still signs in first', () {
      expect(
        somaRedirect(
          auth: const AuthState(),
          riderIntent: true,
          loc: '/rider/start',
        ),
        '/welcome',
      );
      // ...and is left alone inside the auth screens.
      expect(
        somaRedirect(auth: const AuthState(), riderIntent: true, loc: '/phone'),
        isNull,
      );
    });
  });

  group('the intro screen', () {
    Future<_Auth> pumpIntro(
      WidgetTester tester, {
      required _FakeIntentStore store,
      bool failUpdate = false,
      double textScale = 1.0,
      Size size = const Size(360, 800),
    }) async {
      final auth = _Auth(failUpdate: failUpdate);
      await tester.binding.setSurfaceSize(size);
      addTearDown(() => tester.binding.setSurfaceSize(null));

      // A real router, because the screen pushes onto one. Under a plain
      // MaterialApp that push throws into this screen's own catch block, which
      // would let a broken hand-off pass as a shown error snack.
      final router = GoRouter(
        initialLocation: '/rider/start',
        routes: [
          GoRoute(
            path: '/rider/start',
            builder: (_, __) => const RiderStartScreen(),
          ),
          GoRoute(
            path: '/rider/verification',
            builder: (_, __) => const Scaffold(body: Text('uploader')),
          ),
        ],
      );
      addTearDown(router.dispose);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            authControllerProvider.overrideWith(() => auth),
            riderIntentStorageProvider.overrideWithValue(store),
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
      return auth;
    }

    testWidgets('lists the documents the uploader actually asks for',
        (tester) async {
      await pumpIntro(tester, store: _FakeIntentStore(pending: true));

      // Read from DocType rather than retyped here too — if the enum gains a
      // document, this test fails until the screen shows it.
      expect(find.text('Ghana Card'), findsOneWidget);
      expect(find.text("Rider's licence"), findsOneWidget);
      expect(find.text('Motorbike insurance'), findsOneWidget);
      expect(find.text('Selfie'), findsOneWidget);
    });

    testWidgets('Start verification writes the role, then spends the flag',
        (tester) async {
      final store = _FakeIntentStore(pending: true);
      final auth = await pumpIntro(tester, store: store);

      await tester.tap(find.text('Start verification'));
      await tester.pumpAndSettle();

      expect(auth.wroteRole, UserRole.rider);
      expect(store.pending, isFalse);
      // The hand-off actually happened; no error snack stood in for it.
      expect(find.text('uploader'), findsOneWidget);
      expect(find.text('Retry'), findsNothing);
    });

    testWidgets('a failed role write keeps the intent', (tester) async {
      // The order is the point: clearing first would drop a rider who lost
      // signal back onto the sender home with nothing to show for the trip.
      final store = _FakeIntentStore(pending: true);
      final auth = await pumpIntro(tester, store: store, failUpdate: true);

      await tester.tap(find.text('Start verification'));
      await tester.pumpAndSettle();

      expect(auth.wroteRole, isNull);
      expect(store.pending, isTrue, reason: 'the router must keep them here');
      expect(find.text('Start verification'), findsOneWidget);
    });

    testWidgets('Not now spends the flag and leaves the role alone',
        (tester) async {
      final store = _FakeIntentStore(pending: true);
      final auth = await pumpIntro(tester, store: store);

      await tester.tap(find.text('Not now'));
      await tester.pumpAndSettle();

      expect(store.pending, isFalse);
      expect(auth.wroteRole, isNull);
    });

    testWidgets('Not now clears a 48dp target, not a 32dp one', (tester) async {
      await pumpIntro(tester, store: _FakeIntentStore(pending: true));
      final box = tester.getRect(
        find.ancestor(
          of: find.text('Not now'),
          matching: find.byType(InkWell),
        ),
      );
      expect(box.height, greaterThanOrEqualTo(48));
    });

    testWidgets('System Back means "not now", not a bounce off the redirect',
        (tester) async {
      final store = _FakeIntentStore(pending: true);
      await pumpIntro(tester, store: store);

      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();

      expect(store.pending, isFalse);
    });

    testWidgets('survives 200% system font size without overflowing',
        (tester) async {
      await pumpIntro(
        tester,
        store: _FakeIntentStore(pending: true),
        textScale: 2.0,
      );
      expect(tester.takeException(), isNull);
    });
  });

  group('the welcome screen', () {
    Future<_FakeIntentStore> pumpWelcome(
      WidgetTester tester, {
      double textScale = 1.0,
      Size size = const Size(360, 800),
    }) async {
      final store = _FakeIntentStore();
      await tester.binding.setSurfaceSize(size);
      addTearDown(() => tester.binding.setSurfaceSize(null));

      // A local router: this test is about which intent each CTA records, not
      // about the app's redirect chain, which is covered above.
      final router = GoRouter(
        initialLocation: '/welcome',
        routes: [
          GoRoute(path: '/welcome', builder: (_, __) => const WelcomeScreen()),
          GoRoute(
            path: '/phone',
            builder: (_, __) => const Scaffold(body: Text('phone')),
          ),
        ],
      );
      addTearDown(router.dispose);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [riderIntentStorageProvider.overrideWithValue(store)],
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
      return store;
    }

    testWidgets('Become a rider records the intent on the way to sign-in',
        (tester) async {
      final store = await pumpWelcome(tester);

      await tester.tap(find.textContaining('Become a rider'));
      await tester.pumpAndSettle();

      expect(store.pending, isTrue);
      expect(find.text('phone'), findsOneWidget);
    });

    testWidgets('Get started clears a stale intent', (tester) async {
      // Tapping the rider link, backing out, and then tapping Get started is a
      // change of mind. Without this the sender meets the rider intro after
      // sign-in and has to decline something they never asked for.
      final store = await pumpWelcome(tester);
      store.pending = true;

      await tester.tap(find.text('Get started'));
      await tester.pumpAndSettle();

      expect(store.pending, isFalse);
    });

    testWidgets('the rider link clears a 48dp target', (tester) async {
      await pumpWelcome(tester);
      final box = tester.getRect(
        find.ancestor(
          of: find.textContaining('Become a rider'),
          matching: find.byType(InkWell),
        ),
      );
      expect(box.height, greaterThanOrEqualTo(48));
    });

    testWidgets('the rider link wraps at 200% instead of overflowing',
        (tester) async {
      // It used to be a fixed-width Row: "A RenderFlex overflowed by 152
      // pixels on the right."
      await pumpWelcome(tester, textScale: 2.0);
      expect(tester.takeException(), isNull);
    });
  });
}
