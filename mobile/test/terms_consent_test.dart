// The sign-up terms gate is a liability control, not decoration: a user must
// be shown — and recorded as accepting — a specific version of the terms
// before they get an account. These pin the two halves that make that true:
// the gate re-prompts whenever the shipped version moves, and the shipped
// terms actually carry the risk-shifting spine.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:soma/core/providers/providers.dart';
import 'package:soma/core/storage/terms_progress_storage.dart';
import 'package:soma/features/auth/domain/auth_entities.dart';
import 'package:soma/features/auth/presentation/auth_controller.dart';
import 'package:soma/features/onboarding/presentation/terms_consent_screen.dart';
import 'package:soma/features/support/domain/legal_content.dart';
import 'package:soma/shared/widgets/primary_button.dart';

/// Records the calls the screen makes instead of reaching the network, and
/// starts from a signed-in user who has not accepted anything.
class _FakeAuthController extends AuthController {
  bool accepted = false;
  bool loggedOut = false;

  @override
  AuthState build() => AuthState(
        user: const AppUser(
          id: 'u1',
          phone: '+233240000000',
          role: UserRole.sender,
          name: 'Ama',
        ),
      );

  @override
  Future<void> acceptTerms() async => accepted = true;

  @override
  Future<void> logout() async => loggedOut = true;
}

/// In-memory stand-in; the real one talks to the platform keystore, which does
/// not exist under `flutter test`.
class _FakeTermsProgress implements TermsProgressStorage {
  _FakeTermsProgress({this.savedVersion, this.savedFraction});

  String? savedVersion;
  double? savedFraction;
  bool cleared = false;

  @override
  Future<double?> read(String version) async =>
      version == savedVersion ? savedFraction : null;

  @override
  Future<void> write(String version, double fraction) async {
    savedVersion = version;
    savedFraction = fraction;
  }

  @override
  Future<void> clear() async {
    cleared = true;
    savedVersion = null;
    savedFraction = null;
  }
}

void main() {
  group('the consent gate', () {
    AppUser userAccepting(String? version) => AppUser(
          id: 'u1',
          phone: '+233240000000',
          role: UserRole.sender,
          name: 'Ama',
          termsAcceptedVersion: version,
        );

    test('a user who has not accepted the current terms is held at the gate', () {
      expect(AuthState(user: userAccepting(null)).needsTerms, isTrue);
      // An old acceptance no longer counts once the version is bumped — that
      // re-prompt is what keeps the record matched to the terms actually shown.
      expect(AuthState(user: userAccepting('2000-01-01')).needsTerms, isTrue);
    });

    test('a user on the current version is let through', () {
      expect(AuthState(user: userAccepting(termsVersion)).needsTerms, isFalse);
    });

    test('a logged-out session is never gated on terms', () {
      expect(const AuthState().needsTerms, isFalse);
    });

    test('the accepted version round-trips through the profile json', () {
      final user = AppUser.fromJson({
        'id': 'u1',
        'phone': '+233240000000',
        'role': 'sender',
        'name': 'Ama',
        'terms_accepted_version': termsVersion,
      });
      expect(user.termsAcceptedVersion, termsVersion);
    });

    test('a profile with no acceptance parses to null, not a crash', () {
      final user = AppUser.fromJson({
        'id': 'u1',
        'phone': '+233240000000',
        'role': 'sender',
      });
      expect(user.termsAcceptedVersion, isNull);
    });
  });

  group('the liability terms', () {
    test('the shipped version stamps the shipped document', () {
      // The gate re-prompts on the version string and the user reads the date;
      // they must not drift apart, so bump both together.
      expect(termsVersion, '2026-08-09');
      // And they must be the *same* date. Checking only for '2026' let the
      // displayed date fall a version behind while this still passed, which is
      // the one drift the comment above is warning about.
      const months = [
        'January', 'February', 'March', 'April', 'May', 'June',
        'July', 'August', 'September', 'October', 'November', 'December',
      ];
      final parts = termsVersion.split('-');
      final expected =
          '${int.parse(parts[2])} ${months[int.parse(parts[1]) - 1]} ${parts[0]}';
      expect(termsOfService.updated, contains(expected));
    });

    test('the terms carry the risk-shifting spine', () {
      final headings = termsOfService.sections.map((s) => s.heading).toList();
      expect(headings, contains('Limitation of liability'));
      expect(headings.any((h) => h.contains('indemnity')), isTrue);
      expect(headings.any((h) => h.contains('independent')), isTrue);
      expect(headings.any((h) => h.contains('Assumption of risk')), isTrue);
    });

    test('OkadaDrop is framed as an intermediary, not a carrier', () {
      final whatItIs = termsOfService.sections.first;
      expect(whatItIs.body, contains('not a courier'));
    });

    test('the unwaivable carve-out is kept, so the limit stays enforceable', () {
      final liability = termsOfService.sections
          .firstWhere((s) => s.heading == 'Limitation of liability');
      expect(liability.body.toLowerCase(), contains('death or personal injury'));
    });
  });

  // The gate is only worth having if it holds, and only defensible if it can be
  // refused. Both halves used to be broken — a chip skipped the document in one
  // tap, and there was no way off the screen at all — so both are pinned here.
  Future<(_FakeAuthController, _FakeTermsProgress)> pumpGate(
    WidgetTester tester, {
    _FakeTermsProgress? progress,
    double textScale = 1.0,
  }) async {
    final auth = _FakeAuthController();
    final store = progress ?? _FakeTermsProgress();
    final container = ProviderContainer(
      overrides: [
        authControllerProvider.overrideWith(() => auth),
        termsProgressStorageProvider.overrideWithValue(store),
      ],
    );
    addTearDown(container.dispose);
    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(
          // Scaled off the real MediaQuery rather than a fresh one, so the
          // screen still sees the view's size and insets.
          home: Builder(
            builder: (context) => MediaQuery(
              data: MediaQuery.of(context)
                  .copyWith(textScaler: TextScaler.linear(textScale)),
              child: const TermsConsentScreen(),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    return (auth, store);
  }

  bool agreeEnabled(WidgetTester tester) =>
      tester.widget<PrimaryButton>(find.byType(PrimaryButton)).onPressed != null;

  Future<void> scrollToEnd(WidgetTester tester) async {
    await tester.drag(
        find.byType(SingleChildScrollView), const Offset(0, -20000));
    await tester.pumpAndSettle();
  }

  group('the gate has no bypass', () {
    testWidgets('agree is dead until the document is read to the end',
        (tester) async {
      await pumpGate(tester);
      expect(agreeEnabled(tester), isFalse);
      await scrollToEnd(tester);
      expect(agreeEnabled(tester), isTrue);
    });

    testWidgets('nothing on the screen scrolls to the end for you',
        (tester) async {
      await pumpGate(tester);
      // The regression: a "Read to the end" chip sat over the bottom fade,
      // animated to maxScrollExtent, and unlocked agree on arrival — 450ms and
      // no words read. The fade that replaced it is decorative and
      // pointer-transparent, so a tap where the chip used to be does nothing.
      expect(find.text('Read to the end'), findsNothing);
      final list = find.byType(SingleChildScrollView);
      await tester.tapAt(tester.getBottomLeft(list).translate(120, -24));
      await tester.pumpAndSettle();
      expect(agreeEnabled(tester), isFalse);
    });

    testWidgets('section headings outrank the body they head', (tester) async {
      await pumpGate(tester);
      // The regression: headings were `labelBold` (14dp) against 16dp body —
      // two pixels *smaller* than the text they head. In a nineteen-section
      // document the headings are the only navigation a reader has, and below
      // body size they stopped reading as structure at all. Shipped on both
      // legal surfaces, so it is pinned rather than eyeballed.
      final section = termsOfService.sections.first;
      await tester.scrollUntilVisible(
        find.text(section.heading),
        200,
        scrollable: find.byType(Scrollable).last,
      );
      // Compared against its *own* body, which starts immediately below it, so
      // both are laid out together whatever the viewport.
      final heading = tester.widget<Text>(find.text(section.heading));
      final body = tester.widget<Text>(find.text(section.body));
      expect(heading.style!.fontSize, greaterThan(body.style!.fontSize!));
      expect(
        heading.style!.fontWeight!.value,
        greaterThan(body.style!.fontWeight!.value),
      );
    });

    testWidgets('the status line says where in the document you are',
        (tester) async {
      await pumpGate(tester);
      // Read the keyed line rather than matching text: the bar also lays out
      // invisible copies of every other state to reserve its height, so the
      // words appear more than once in the tree by design.
      String status() => tester
          .widget<Text>(
            find
                .descendant(
                  of: find.byKey(termsStatusLineKey),
                  matching: find.byType(Text),
                )
                .first,
          )
          .data!;

      expect(status(), contains('Scroll to the end'));
      await tester.drag(
          find.byType(SingleChildScrollView), const Offset(0, -1200));
      await tester.pumpAndSettle();
      expect(status(), contains('of ${termsOfService.sections.length}'));
    });
  });

  group('an interrupted read', () {
    testWidgets('resumes where it stopped', (tester) async {
      await pumpGate(
        tester,
        progress: _FakeTermsProgress(
          savedVersion: termsVersion,
          savedFraction: 1,
        ),
      );
      // Restored to the end of the document they had genuinely scrolled
      // through, so the gate is open — that read still counts.
      expect(agreeEnabled(tester), isTrue);
    });

    testWidgets('does not carry over to a different version of the terms',
        (tester) async {
      await pumpGate(
        tester,
        progress: _FakeTermsProgress(
          savedVersion: '2000-01-01',
          savedFraction: 1,
        ),
      );
      // Resuming into a document they were never shown is exactly the hole the
      // version key exists to close.
      expect(agreeEnabled(tester), isFalse);
    });

    testWidgets('is recorded as scrolling happens', (tester) async {
      final (_, store) = await pumpGate(tester);
      await tester.drag(
          find.byType(SingleChildScrollView), const Offset(0, -600));
      await tester.pumpAndSettle();
      // The write is debounced off the scroll frames.
      await tester.pump(const Duration(seconds: 1));
      expect(store.savedVersion, termsVersion);
      expect(store.savedFraction, greaterThan(0));
    });
  });

  group('refusing is possible', () {
    testWidgets('declining signs the user out', (tester) async {
      final (auth, _) = await pumpGate(tester);
      await tester.tap(find.text('I don’t agree'));
      await tester.pumpAndSettle();
      expect(find.text('Don’t agree to the terms?'), findsOneWidget);
      await tester.tap(find.text('Sign out'));
      await tester.pumpAndSettle();
      expect(auth.loggedOut, isTrue);
    });

    testWidgets('system Back asks instead of dropping out of the app',
        (tester) async {
      await pumpGate(tester);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.text('Don’t agree to the terms?'), findsOneWidget);
    });

    testWidgets('backing out of the dialog leaves the session alone',
        (tester) async {
      final (auth, _) = await pumpGate(tester);
      await tester.tap(find.text('I don’t agree'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Keep reading'));
      await tester.pumpAndSettle();
      expect(auth.loggedOut, isFalse);
      expect(find.byType(TermsConsentScreen), findsOneWidget);
    });
  });

  testWidgets('the gate still fits a narrow phone at 200% font size',
      (tester) async {
    // Android font size goes to 200%, and this screen stacks a heading, a
    // paragraph, the scroll box, a status line and two buttons in one column —
    // the shape that overflows first when every fixed part grows and only the
    // box can give way.
    tester.view.physicalSize = const Size(360, 800);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    await pumpGate(tester, textScale: 2.0);
    expect(tester.takeException(), isNull);
    // Still usable, not merely un-crashed: both controls have to be reachable.
    expect(find.byType(PrimaryButton), findsOneWidget);
    expect(find.text('I don’t agree'), findsOneWidget);
  });

  testWidgets('accepting records consent and drops the saved position',
      (tester) async {
    final (auth, store) = await pumpGate(tester);
    await scrollToEnd(tester);
    await tester.tap(find.text('I agree — continue'));
    await tester.pumpAndSettle();
    expect(auth.accepted, isTrue);
    expect(store.cleared, isTrue);
  });
}
