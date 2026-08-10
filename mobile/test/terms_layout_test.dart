// Geometry of the consent gate, measured in the font it actually ships in.
//
// `flutter test` does not load bundled asset fonts: text renders in the test
// font, whose every glyph is one em wide — about twice Hanken Grotesk's average
// advance. Anything that measures wrapping, line counts, or the height of a
// text-sized box is therefore measuring a document roughly 1.6x too tall, which
// is fine for "does it overflow" (the test font is the harsher case) and wrong
// for "how big is this". These load the real font first.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show FontLoader, rootBundle;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:soma/core/providers/providers.dart';
import 'package:soma/core/storage/terms_progress_storage.dart';
import 'package:soma/features/auth/domain/auth_entities.dart';
import 'package:soma/features/auth/presentation/auth_controller.dart';
import 'package:soma/features/onboarding/presentation/terms_consent_screen.dart';
import 'package:soma/features/support/domain/legal_content.dart';

class _Auth extends AuthController {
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
  Future<void> acceptTerms() async {}

  @override
  Future<void> logout() async {}
}

class _Progress implements TermsProgressStorage {
  @override
  Future<double?> read(String version) async => null;
  @override
  Future<void> write(String version, double fraction) async {}
  @override
  Future<void> clear() async {}
}

/// Loads the shipped family so measurements reflect the shipped layout.
Future<void> loadSomaFont() async {
  final loader = FontLoader('HankenGrotesk');
  for (final weight in [
    'Regular',
    'Medium',
    'SemiBold',
    'Bold',
    'ExtraBold',
  ]) {
    loader.addFont(rootBundle.load('assets/fonts/HankenGrotesk-$weight.ttf'));
  }
  await loader.load();
}

void main() {
  setUpAll(loadSomaFont);

  Future<void> pumpGate(
    WidgetTester tester, {
    double textScale = 1.0,
    Size size = const Size(360, 800),
  }) async {
    tester.view.physicalSize = size;
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final container = ProviderContainer(
      overrides: [
        authControllerProvider.overrideWith(_Auth.new),
        termsProgressStorageProvider.overrideWithValue(_Progress()),
      ],
    );
    addTearDown(container.dispose);
    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: MaterialApp(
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
  }

  double readingArea(WidgetTester tester) =>
      tester.getSize(find.byType(SingleChildScrollView)).height;

  for (final scale in [1.0, 2.0]) {
    testWidgets('the reading area holds still from first line to last '
        'at ${scale}x', (tester) async {
      await pumpGate(tester, textScale: scale);

      // Three states, three sentences, one bar that sizes itself to whichever
      // is showing. When the accepted-state line ran to an extra line the bar
      // grew and the document's viewport shrank by 19dp — the page moving
      // under the reader at the one moment they are looking for the button.
      final atStart = readingArea(tester);

      await tester.drag(
          find.byType(SingleChildScrollView), Offset(0, -1500 * scale));
      await tester.pumpAndSettle();
      final midway = readingArea(tester);

      await tester.drag(
          find.byType(SingleChildScrollView), const Offset(0, -90000));
      await tester.pumpAndSettle();
      final atEnd = readingArea(tester);

      expect(midway, atStart);
      expect(atEnd, atStart);
    });
  }

  for (final size in [
    const Size(360, 800),
    const Size(900, 1400),
    const Size(1280, 900),
  ]) {
    testWidgets('the line stays readable at ${size.width.toInt()}dp wide',
        (tester) async {
      await pumpGate(tester, size: size);
      await tester.scrollUntilVisible(
        find.text(termsOfService.intro),
        200,
        scrollable: find.byType(Scrollable).last,
      );
      final paragraph = tester.getSize(find.text(termsOfService.intro));
      final lines = (paragraph.height / 24).round();
      final measure = termsOfService.intro.length / lines;

      // A phone at 360dp cannot reach the comfortable 65–75 band — 38
      // characters is what the device allows once the gutter is paid. What it
      // must not do is run away on a big screen: uncapped, a 900dp tablet put
      // the terms at 104 characters a line.
      expect(measure, lessThan(75));
    });
  }

  testWidgets('the action bar leaves the document most of the screen',
      (tester) async {
    await pumpGate(tester, textScale: 2.0);
    // 200% system font is the case that squeezes a fixed bar hardest, and it is
    // set by exactly the people who most need to read the thing above it.
    final bar = 800 - readingArea(tester);
    expect(bar / 800, lessThan(0.45));
  });
}
