// The permission primer's whole job is to ask and then respond to the answer.
// It used to fire `request()`, discard the result and advance, which made four
// very different outcomes indistinguishable — including the one where Android
// shows no dialog at all and the button is inert. These pin each branch to
// something the user can see, because the failure mode here is silent by
// construction: a screen that ignores the answer looks identical to one that
// got the answer it wanted.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:soma/core/permissions/app_permissions.dart';
import 'package:soma/core/providers/providers.dart';
import 'package:soma/core/theme/app_theme.dart';
import 'package:soma/features/auth/domain/auth_entities.dart';
import 'package:soma/features/auth/presentation/auth_controller.dart';
import 'package:soma/features/onboarding/presentation/permission_onboarding_screen.dart';
import 'package:soma/shared/widgets/primary_button.dart';

/// Scripts what the OS says, and records what was asked. The real plugin throws
/// under `flutter test` — which the screen reads as [PermissionState.unavailable]
/// — so every branch except that one needs this seam.
class _ScriptedPermissions implements AppPermissions {
  _ScriptedPermissions({
    Map<Permission, PermissionState>? initial,
    Map<Permission, PermissionState>? onRequest,
  })  : _initial = initial ?? {},
        _onRequest = onRequest ?? {};

  final Map<Permission, PermissionState> _initial;
  final Map<Permission, PermissionState> _onRequest;

  final requested = <Permission>[];
  int settingsOpened = 0;

  /// Lets a test play "the user granted it in the settings app and came back".
  void setStatus(Permission permission, PermissionState state) =>
      _initial[permission] = state;

  @override
  Future<PermissionState> status(Permission permission) async =>
      _initial[permission] ?? PermissionState.denied;

  @override
  Future<PermissionState> request(Permission permission) async {
    requested.add(permission);
    final result = _onRequest[permission] ?? PermissionState.denied;
    _initial[permission] = result;
    return result;
  }

  @override
  Future<bool> openSettings() async {
    settingsOpened++;
    return true;
  }
}

class _FakeAuthController extends AuthController {
  bool onboarded = false;

  @override
  AuthState build() => const AuthState(
        user: AppUser(
          id: 'u1',
          phone: '+233240000000',
          role: UserRole.sender,
          name: 'Ama Mensah',
        ),
        needsOnboarding: true,
      );

  @override
  Future<void> completeOnboarding() async => onboarded = true;
}

Future<_ScriptedPermissions> _pumpPrimer(
  WidgetTester tester, {
  Map<Permission, PermissionState>? initial,
  Map<Permission, PermissionState>? onRequest,
  _FakeAuthController? auth,
  Brightness brightness = Brightness.light,
}) async {
  final permissions =
      _ScriptedPermissions(initial: initial, onRequest: onRequest);
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        appPermissionsProvider.overrideWithValue(permissions),
        authControllerProvider.overrideWith(() => auth ?? _FakeAuthController()),
      ],
      child: MaterialApp.router(
        theme: brightness == Brightness.dark
            ? SomaTheme.dark()
            : SomaTheme.light(),
        // A real router, because finishing onboarding is a `go('/home')` — the
        // screen's last act, and the one a fake would quietly swallow.
        routerConfig: GoRouter(
          routes: [
            GoRoute(
              path: '/',
              builder: (_, __) => const PermissionOnboardingScreen(),
            ),
            GoRoute(
              path: '/home',
              builder: (_, __) => const Scaffold(body: Text('home')),
            ),
          ],
        ),
      ),
    ),
  );
  // Two pumps: one for the widget, one for the async status check that decides
  // which step opens.
  await tester.pumpAndSettle();
  return permissions;
}

String _primaryLabel(WidgetTester tester) =>
    tester.widget<PrimaryButton>(find.byType(PrimaryButton)).label;

void main() {
  group('the permission primer', () {
    testWidgets('a blocked permission offers settings, not a dead button',
        (tester) async {
      // Android after the second refusal: `request()` returns immediately and
      // raises no dialog. The old screen kept a button reading "Enable
      // location" that could not possibly enable anything, then advanced.
      final permissions = await _pumpPrimer(
        tester,
        onRequest: {Permission.location: PermissionState.blocked},
      );

      expect(_primaryLabel(tester), 'Turn on location');
      await tester.tap(find.byType(PrimaryButton));
      await tester.pumpAndSettle();

      expect(_primaryLabel(tester), 'Open settings',
          reason: 'the button must stop promising what it cannot do');
      expect(find.textContaining('switched off for OkadaDrop'), findsOneWidget);

      await tester.tap(find.byType(PrimaryButton));
      await tester.pumpAndSettle();
      expect(permissions.settingsOpened, 1);
    });

    testWidgets('declining stays put and says what it costs', (tester) async {
      await _pumpPrimer(
        tester,
        onRequest: {Permission.location: PermissionState.denied},
      );

      expect(find.textContaining('closest riders'), findsOneWidget);
      await tester.tap(find.byType(PrimaryButton));
      await tester.pumpAndSettle();

      // Same step — not silently advanced past.
      expect(find.text('Find riders near you'), findsOneWidget);
      expect(find.textContaining('type your pickup address'), findsOneWidget);
      // And the way out is still there, now named for what it does.
      expect(find.text('Continue anyway'), findsOneWidget);
    });

    testWidgets('granting confirms, then moves on', (tester) async {
      await _pumpPrimer(
        tester,
        onRequest: {Permission.location: PermissionState.granted},
      );

      await tester.tap(find.byType(PrimaryButton));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 300));

      expect(find.text('Location is on'), findsOneWidget,
          reason: 'a granted permission has to be visibly acknowledged');
      expect(find.byIcon(Icons.check_circle), findsOneWidget);

      // The dwell then carries the user to the notification step.
      await tester.pumpAndSettle(const Duration(seconds: 2));
      expect(find.text('Know when your package moves'), findsOneWidget);
    });

    testWidgets('a permission already held is never primed for', (tester) async {
      final permissions = await _pumpPrimer(
        tester,
        initial: {Permission.location: PermissionState.granted},
      );

      // Opens on notifications; location is not re-asked, which is what used to
      // produce a button that raised no dialog on a reinstall.
      expect(find.text('Know when your package moves'), findsOneWidget);
      expect(find.text('Find riders near you'), findsNothing);
      expect(permissions.requested, isEmpty);
    });

    testWidgets('holding both skips the screen entirely', (tester) async {
      final auth = _FakeAuthController();
      await _pumpPrimer(
        tester,
        auth: auth,
        initial: {
          Permission.location: PermissionState.granted,
          Permission.notification: PermissionState.granted,
        },
      );

      expect(auth.onboarded, isTrue);
      expect(find.text('home'), findsOneWidget);
    });

    testWidgets('Back walks from step two to step one', (tester) async {
      await _pumpPrimer(
        tester,
        initial: {Permission.location: PermissionState.granted},
      );
      expect(find.text('Know when your package moves'), findsOneWidget);

      // The Android system Back gesture. Before PopScope this popped the route
      // out from under a two-step flow and left the app.
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();

      expect(find.text('Find riders near you'), findsOneWidget);
    });

    testWidgets('the progress bar counts the whole sign-up', (tester) async {
      await _pumpPrimer(tester);
      // Terms and name are already behind the user; a fresh "1 of 2" here told
      // someone two screens deep they were at the start.
      expect(
        find.bySemanticsLabel('Step 3 of 4'),
        findsOneWidget,
      );
    });

    testWidgets('a platform without the permission is not a dead end',
        (tester) async {
      // Web, and the plugin's own MissingPluginException. Nothing to ask for
      // and nothing to explain — the flow has to carry on regardless.
      final auth = _FakeAuthController();
      await _pumpPrimer(
        tester,
        auth: auth,
        onRequest: {
          Permission.location: PermissionState.unavailable,
          Permission.notification: PermissionState.unavailable,
        },
      );

      await tester.tap(find.byType(PrimaryButton));
      await tester.pumpAndSettle();
      await tester.tap(find.byType(PrimaryButton));
      await tester.pumpAndSettle();

      expect(auth.onboarded, isTrue);
    });

    testWidgets('the illustration follows the scheme', (tester) async {
      // The stills replaced a pair of animations drawn on an opaque white
      // canvas, which on dark was a white block on a near-black screen.
      for (final (brightness, expected) in [
        (Brightness.light, 'lib/assets/location_light.webp'),
        (Brightness.dark, 'lib/assets/location_dark.webp'),
      ]) {
        await _pumpPrimer(tester, brightness: brightness);
        final image = tester.widget<Image>(find.byType(Image));
        // Wrapped in a ResizeImage: the illustration is decoded at draw size
        // rather than at source size.
        final resize = image.image as ResizeImage;
        expect((resize.imageProvider as AssetImage).assetName, expected);
      }
    });
  });
}
