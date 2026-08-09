// Spatial invariants for the screens that open the app.
//
// These pin the things that were wrong and are easy to make wrong again: a
// `Spacer` with no floor, a headline hard-wrapped for one width, a column with
// no cap on its measure, and a tap target below Material's floor. All of them
// look fine on the phone you happen to be testing on and break on the next
// one, which is exactly the class of bug that needs a test rather than an eye.
//
// The onboarding screens are covered as a set on purpose. Welcome was fixed and
// pinned first; phone and OTP kept every one of the same defects for as long as
// nothing measured them.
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
import 'package:soma/features/auth/presentation/otp_screen.dart';
import 'package:soma/features/auth/presentation/phone_screen.dart';
import 'package:soma/features/auth/presentation/welcome_screen.dart';
import 'package:soma/features/rider/presentation/rider_start_screen.dart';
import 'package:soma/features/support/domain/legal_content.dart';
import 'package:soma/shared/widgets/primary_button.dart';
import 'package:soma/shared/widgets/secondary_link.dart';

const _body =
    'Book an okada rider in seconds, then watch your package move in real time.';
const _lastProof = 'Watch your package move, the whole way.';

/// Roughly what an Android soft keyboard takes. Both input screens autofocus,
/// so this — not the bare viewport — is the state they are actually used in,
/// and it is the state in which an unfloored `Spacer` collapses.
const _keyboard = EdgeInsets.only(bottom: 300);

class _Store implements RiderIntentStorage {
  _Store({this.pending = true});
  bool pending;
  @override
  Future<bool> isPending() async => pending;
  @override
  Future<void> markPending() async => pending = true;
  @override
  Future<void> clear() async => pending = false;
}

/// Captures what the screen actually hands the API, which is where the
/// trunk-zero bug lived: the field looked fine and the wrong string left it.
class _RecordingAuth extends AuthController {
  static String? lastPhone;

  @override
  AuthState build() => const AuthState();

  @override
  Future<void> requestOtp(String phone) async => lastPhone = phone;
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
    EdgeInsets viewInsets = EdgeInsets.zero,
    bool riderPending = true,
    bool recordAuth = false,
    // OTP runs a one-second periodic countdown, which never settles.
    bool settle = true,
  }) async {
    await tester.binding.setSurfaceSize(size);
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final router = GoRouter(
      initialLocation: '/',
      routes: [
        GoRoute(path: '/', builder: (_, __) => screen),
        GoRoute(path: '/phone', builder: (_, __) => const SizedBox()),
        GoRoute(path: '/otp', builder: (_, __) => const SizedBox()),
        GoRoute(path: '/legal/terms', builder: (_, __) => const SizedBox()),
        GoRoute(path: '/legal/privacy', builder: (_, __) => const SizedBox()),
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
          authControllerProvider.overrideWith(
            recordAuth ? _RecordingAuth.new : _Auth.new,
          ),
          riderIntentStorageProvider.overrideWithValue(
            _Store(pending: riderPending),
          ),
        ],
        child: MediaQuery(
          data: MediaQueryData(
            size: size,
            textScaler: TextScaler.linear(textScale),
            viewInsets: viewInsets,
          ),
          child: MaterialApp.router(
            theme: SomaTheme.light(),
            routerConfig: router,
          ),
        ),
      ),
    );
    if (settle) {
      await tester.pumpAndSettle();
    } else {
      await tester.pump();
      await tester.pump();
    }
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
      expect(find.text(_lastProof), findsOneWidget);
      // Payment method is a Confirm & pay decision, not a welcome-screen
      // trust claim; the proof group is about the rider and the parcel.
      expect(find.textContaining('Mobile Money'), findsNothing);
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

  group('the phone screen', () {
    Future<void> open(
      WidgetTester tester, {
      Size size = const Size(412, 915),
      double textScale = 1.0,
      EdgeInsets viewInsets = EdgeInsets.zero,
      bool rider = false,
      bool recordAuth = false,
    }) => pump(
      tester,
      screen: const PhoneScreen(),
      size: size,
      textScale: textScale,
      viewInsets: viewInsets,
      riderPending: rider,
      recordAuth: recordAuth,
    );

    testWidgets('sends a trunk-zeroed number as a valid E.164 number', (
      tester,
    ) async {
      // "024 123 4567" is how a Ghana number is written on the SIM pack, and
      // pasting "+233" onto it produced +2330241234567 — 13 digits, which
      // cleared the field's own check and the backend's pattern and went to the
      // SMS provider as a number that does not exist.
      _RecordingAuth.lastPhone = null;
      await open(tester, recordAuth: true);
      await tester.enterText(find.byType(TextField), '0241234567');
      await tester.pump();

      expect(
        tester.widget<PrimaryButton>(find.byType(PrimaryButton)).onPressed,
        isNotNull,
        reason: 'a number with the trunk zero is a valid number',
      );
      await tester.tap(find.byType(PrimaryButton));
      await tester.pumpAndSettle();
      expect(_RecordingAuth.lastPhone, '+233241234567');
    });

    testWidgets('takes a pasted international number', (tester) async {
      await open(tester);
      await tester.enterText(find.byType(TextField), '+233 24 123 4567');
      await tester.pump();
      // The old digits-only filter flattened this to 233241234567.
      expect(find.text('241234567'), findsOneWidget);
      expect(
        tester.widget<PrimaryButton>(find.byType(PrimaryButton)).onPressed,
        isNotNull,
      );
    });

    testWidgets('refuses a number that runs past nine digits', (tester) async {
      // The old check was a lower bound with no ceiling.
      await open(tester);
      await tester.enterText(find.byType(TextField), '24123456789');
      await tester.pump();
      expect(
        tester.widget<PrimaryButton>(find.byType(PrimaryButton)).onPressed,
        isNull,
      );
      expect(find.textContaining('9 digits'), findsOneWidget);
    });

    // Both welcome CTAs land here and are told apart only by the flag they
    // wrote on the way, so the heading is the only thing that can acknowledge
    // the choice. Two tests, not one: `riderIntentProvider` hydrates once per
    // container, and a second pumpWidget reuses it.
    testWidgets('greets a sender with the task', (tester) async {
      await open(tester, rider: false);
      expect(find.text('What’s your number?'), findsOneWidget);
    });

    testWidgets('acknowledges the rider door', (tester) async {
      await open(tester, rider: true);
      expect(find.text('Let’s get you riding'), findsOneWidget);
    });

    testWidgets('never lets the CTA weld itself to the content above it', (
      tester,
    ) async {
      // With the keyboard up — which is the screen's arrival state, because it
      // autofocuses — an unfloored `Spacer` collapses to zero and the button
      // lands flush against the helper line.
      for (final (size, scale) in [
        (const Size(320, 568), 1.0),
        (const Size(360, 800), 2.0),
      ]) {
        await open(tester, size: size, textScale: scale, viewInsets: _keyboard);
        final gap =
            tester.getRect(find.byType(PrimaryButton)).top -
            tester.getRect(find.textContaining('Standard SMS rates')).bottom;
        expect(
          gap,
          greaterThanOrEqualTo(SomaSpacing.xl),
          reason: 'content-to-CTA gap collapsed at $size @ ${scale}x',
        );
      }
    });

    testWidgets('gives both legal links a real touch target', (tester) async {
      // They were TapGestureRecognizer spans in 12dp text: about 17dp of
      // height, on the line that says what the user is agreeing to.
      await open(tester);
      for (final label in ['Terms', 'Privacy Policy']) {
        expect(
          tester.getSize(find.widgetWithText(TextButton, label)).height,
          greaterThanOrEqualTo(48),
          reason: '$label is under Material\'s 48dp floor',
        );
      }
    });

    testWidgets('keeps the consent line centred under the button', (
      tester,
    ) async {
      // A bare Wrap in a start-aligned Column sizes to its own content, so
      // WrapAlignment.center silently does nothing and the line slides left.
      // Measured on a wide screen: at phone width the run nearly fills the
      // column, so a left-aligned line still lands within a few dp of centre
      // and the check would pass on a layout that is wrong.
      await open(tester, size: const Size(841, 701));
      final line = tester.getRect(find.byType(Wrap));
      final button = tester.getRect(find.byType(PrimaryButton));
      expect(
        line.center.dx,
        closeTo(button.center.dx, 1),
        reason: 'the consent line drifted off the button’s centre',
      );
    });

    testWidgets('names the field for a screen reader', (tester) async {
      // The field's only accessible name was its hint, so TalkBack announced
      // "24 123 4567, edit box". This is also why the fix has a test: a bare
      // Semantics wrapper leaves the label on a parent node that never takes
      // focus, so it reads exactly like the bug it was meant to fix.
      final handle = tester.ensureSemantics();
      await open(tester);
      expect(
        tester.getSemantics(find.byType(EditableText)).label,
        contains('Phone number'),
      );
      // Inline, not addTearDown: the framework's own check for leaked handles
      // runs before tear-downs do.
      handle.dispose();
    });

    testWidgets('holds its reading measure on a foldable', (tester) async {
      await open(tester, size: const Size(841, 701));
      expect(
        tester.getSize(find.byType(PrimaryButton)).width,
        lessThanOrEqualTo(SomaSpacing.maxTextColumn),
      );
    });

    testWidgets('survives a small phone and 200% font without overflowing', (
      tester,
    ) async {
      await open(tester, size: const Size(320, 568), viewInsets: _keyboard);
      expect(tester.takeException(), isNull);

      await open(
        tester,
        size: const Size(360, 800),
        textScale: 2.0,
        viewInsets: _keyboard,
      );
      expect(tester.takeException(), isNull);
    });
  });

  group('the code screen', () {
    Future<void> open(
      WidgetTester tester, {
      Size size = const Size(412, 915),
      double textScale = 1.0,
      EdgeInsets viewInsets = EdgeInsets.zero,
    }) => pump(
      tester,
      screen: const OtpScreen(phone: '+233241234567'),
      size: size,
      textScale: textScale,
      viewInsets: viewInsets,
      settle: false,
    );

    testWidgets('never lets the CTA weld itself to the content above it', (
      tester,
    ) async {
      for (final (size, scale) in [
        (const Size(320, 568), 1.0),
        (const Size(360, 800), 2.0),
      ]) {
        await open(tester, size: size, textScale: scale, viewInsets: _keyboard);
        final gap =
            tester.getRect(find.byType(PrimaryButton)).top -
            tester
                .getRect(find.textContaining('Problems receiving the code?'))
                .bottom;
        expect(
          gap,
          greaterThanOrEqualTo(SomaSpacing.xl),
          reason: 'content-to-CTA gap collapsed at $size @ ${scale}x',
        );
      }
    });

    testWidgets('gives resend a real touch target once it wakes up', (
      tester,
    ) async {
      // It was a GestureDetector around 13dp caption text — a ~17dp target for
      // the only escape hatch on the screen a user reaches when something has
      // already gone wrong.
      await open(tester);
      expect(find.textContaining('Resend in'), findsOneWidget);

      await tester.pump(const Duration(seconds: 31));
      expect(find.textContaining('Resend it'), findsOneWidget);
      expect(
        tester.getSize(find.byType(TextButton)).height,
        greaterThanOrEqualTo(48),
      );
    });

    testWidgets('names the code field for a screen reader', (tester) async {
      final handle = tester.ensureSemantics();
      await open(tester);
      expect(
        tester.getSemantics(find.byType(EditableText)).label,
        contains('Verification code'),
      );
      handle.dispose();
    });

    testWidgets('keeps its heading off a hard-wrapped break', (tester) async {
      // A break tuned to one width soft-wraps inside itself once the system
      // font grows; the welcome headline shipped four ragged lines that way.
      await open(tester, size: const Size(360, 800), textScale: 2.0);
      expect(find.text('Check your texts'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('survives a small phone and 200% font without overflowing', (
      tester,
    ) async {
      await open(tester, size: const Size(320, 568), viewInsets: _keyboard);
      expect(tester.takeException(), isNull);

      await open(
        tester,
        size: const Size(360, 800),
        textScale: 2.0,
        viewInsets: _keyboard,
      );
      expect(tester.takeException(), isNull);
    });
  });
}
