// Covers the two things that break when conditions are bad rather than when
// the code is wrong: a request that never reaches the server, and a phone whose
// font size is turned up. Both are ordinary for a sender standing on a street
// in Accra, so both are regression-tested rather than left to manual checking.
import 'dart:io' show SocketException;

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:soma/core/network/api_exception.dart';
import 'package:soma/core/network/dio_client.dart';
import 'package:soma/shared/widgets/error_snack.dart';
import 'package:soma/shared/widgets/primary_button.dart';
import 'package:soma/shared/widgets/soma_bottom_nav.dart';

DioException _dio(DioExceptionType type) =>
    DioException(requestOptions: RequestOptions(path: '/x'), type: type);

Widget _wrap(Widget child, {double textScale = 1.0}) => MaterialApp(
      home: MediaQuery(
        data: MediaQueryData(textScaler: TextScaler.linear(textScale)),
        child: Scaffold(body: Center(child: child)),
      ),
    );

void main() {
  group('error copy never leaks exception text', () {
    test('a non-Dio throwable falls back to the human message', () {
      // The regression: this used to be ApiException(error.toString()), so a
      // SocketException reached the SnackBar complete with host name and errno.
      final raw = const SocketException('Failed host lookup: api.example.com');
      expect(asApiException(raw).message, genericErrorMessage);
      expect(asApiException(raw).message, isNot(contains('host lookup')));
    });

    test('transport failures each say what actually happened', () {
      expect(
        asApiException(_dio(DioExceptionType.connectionError)).message,
        contains('offline'),
      );
      expect(
        asApiException(_dio(DioExceptionType.connectionTimeout)).message,
        contains('too long'),
      );
      // Distinct copy, not one shrug reused — that's the point of the change.
      expect(
        transportMessage(DioExceptionType.connectionError),
        isNot(transportMessage(DioExceptionType.receiveTimeout)),
      );
    });

    test('an ApiException passes through untouched', () {
      const already = ApiException('Rider already assigned.', code: 'conflict');
      expect(asApiException(already).message, 'Rider already assigned.');
      expect(asApiException(already).code, 'conflict');
    });
  });

  group('controls survive the system font size', () {
    testWidgets('the primary button grows instead of overflowing at 2x',
        (tester) async {
      await tester.pumpWidget(
        _wrap(
          const SizedBox(
            width: 320,
            child: PrimaryButton(label: 'Confirm & Pay', trailingArrow: true),
          ),
          textScale: 2.0,
        ),
      );
      await tester.pumpAndSettle();

      // A RenderFlex overflow would have been recorded as an exception here.
      expect(tester.takeException(), isNull);
      expect(
        tester.getSize(find.byType(PrimaryButton)).height,
        greaterThan(56),
        reason: 'the button must absorb the larger label, not clip it',
      );
    });

    testWidgets('56 stays the resting height at normal scale', (tester) async {
      await tester.pumpWidget(
        _wrap(const SizedBox(width: 320, child: PrimaryButton(label: 'Book'))),
      );
      // Guards the other direction too: a minHeight whose child is free to
      // expand would swallow every spare pixel of the column it sits in.
      expect(tester.getSize(find.byType(PrimaryButton)).height, 56);
    });

    testWidgets('the bottom nav rests at its design height at normal scale',
        (tester) async {
      await tester.pumpWidget(_wrap(const SomaBottomNav()));
      // Material 3's standard 80. The hairline is painted by a DecoratedBox,
      // which doesn't reserve layout space the way a bordered Container would.
      expect(tester.getSize(find.byType(SomaBottomNav)).height, 80);
    });

    testWidgets('the bottom nav grows instead of overflowing at 2x',
        (tester) async {
      await tester.pumpWidget(_wrap(const SomaBottomNav(), textScale: 2.0));
      await tester.pumpAndSettle();

      expect(tester.takeException(), isNull);
      expect(
        tester.getSize(find.byType(SomaBottomNav)).height,
        greaterThan(64),
      );
    });
  });

  group('navigation announces itself', () {
    testWidgets('the selected tab carries selected semantics', (tester) async {
      final handle = tester.ensureSemantics();
      await tester.pumpWidget(_wrap(const SomaBottomNav(currentIndex: 1)));

      // The hand-rolled Row of InkWells this replaced announced only the label,
      // so a screen reader user could not tell which tab they were on.
      Finder tab(String label) => find.descendant(
            of: find.byType(NavigationBar),
            matching: find.text(label),
          );

      expect(tester.getSemantics(tab('Activity')),
          isSemantics(isSelected: true));
      expect(tester.getSemantics(tab('Home')),
          isSemantics(isSelected: false));
      handle.dispose();
    });

    testWidgets('tapping a destination reports its index', (tester) async {
      int? tapped;
      await tester.pumpWidget(
        _wrap(SomaBottomNav(onTap: (i) => tapped = i)),
      );
      await tester.tap(find.text('Account'));
      await tester.pumpAndSettle();
      expect(tapped, 2);
    });
  });

  group('the primary button keeps its name while working', () {
    testWidgets('busy state still announces the label', (tester) async {
      final handle = tester.ensureSemantics();
      await tester.pumpWidget(
        _wrap(const PrimaryButton(label: 'Send package', busy: true)),
      );

      // The spinner replaces the label visually; without explicit semantics the
      // button would announce as unnamed exactly while the user is waiting.
      expect(find.text('Send package'), findsNothing);
      expect(
        find.bySemanticsLabel('Send package, in progress'),
        findsOneWidget,
      );
      handle.dispose();
    });
  });

  group('failures offer a way back', () {
    Future<void> pumpSnack(
      WidgetTester tester,
      Object error, {
      VoidCallback? onRetry,
    }) async {
      await tester.pumpWidget(
        _wrap(
          Builder(
            builder: (context) => ElevatedButton(
              onPressed: () =>
                  showErrorSnack(context, error, onRetry: onRetry),
              child: const Text('go'),
            ),
          ),
        ),
      );
      await tester.tap(find.text('go'));
      await tester.pump(); // schedule the snackbar
      await tester.pump(const Duration(milliseconds: 750)); // slide it in
    }

    testWidgets('a retryable failure offers Retry and runs it',
        (tester) async {
      var retried = 0;
      await pumpSnack(
        tester,
        _dio(DioExceptionType.connectionError),
        onRetry: () => retried++,
      );

      expect(find.text('Retry'), findsOneWidget);
      await tester.tap(find.text('Retry'));
      await tester.pump();
      expect(retried, 1);
    });

    testWidgets('no Retry when retrying it would be wrong', (tester) async {
      // A rejected code is the user's to fix; a Retry button there would just
      // resubmit the same wrong digits.
      await pumpSnack(tester, const ApiException('Incorrect code.'));
      expect(find.text('Incorrect code.'), findsOneWidget);
      expect(find.text('Retry'), findsNothing);
    });

    testWidgets('the message is human, not the exception', (tester) async {
      await pumpSnack(
        tester,
        const SocketException('Failed host lookup: api.example.com'),
      );
      expect(find.text(genericErrorMessage), findsOneWidget);
      expect(find.textContaining('host lookup'), findsNothing);
    });
  });

  group('the primary action honours Remove animations', () {
    Widget button({required bool enabled, required bool noAnimations}) =>
        MaterialApp(
          home: Builder(
            builder: (context) => MediaQuery(
              // Copied from the ambient query so the Scaffold still gets a real
              // size; only the one flag under test is overridden.
              data: MediaQuery.of(context)
                  .copyWith(disableAnimations: noAnimations),
              child: Scaffold(
                body: PrimaryButton(
                  label: 'Go',
                  onPressed: enabled ? () {} : null,
                ),
              ),
            ),
          ),
        );

    Color fillOf(WidgetTester tester) => tester
        .widget<Material>(
          find.descendant(
            of: find.byType(PrimaryButton),
            matching: find.byType(Material),
          ),
        )
        .color!;

    testWidgets('the fill crosses rather than cuts', (tester) async {
      await tester.pumpWidget(button(enabled: false, noAnimations: false));
      final inert = fillOf(tester);

      await tester.pumpWidget(button(enabled: true, noAnimations: false));
      await tester.pump(const Duration(milliseconds: 80));
      final partway = fillOf(tester);
      // Started, but nowhere near arrived: this is the middle of the 240ms.
      expect(partway, isNot(inert));

      await tester.pumpAndSettle();
      expect(fillOf(tester), isNot(partway));
    });

    testWidgets('and cuts when the system asks it to', (tester) async {
      // Android's "Remove animations" is an accessibility setting. A shorter
      // animation is not compliance; there has to be nothing left to animate.
      await tester.pumpWidget(button(enabled: false, noAnimations: true));
      await tester.pumpWidget(button(enabled: true, noAnimations: true));
      await tester.pump();
      final afterOneFrame = fillOf(tester);

      await tester.pumpAndSettle();
      expect(fillOf(tester), afterOneFrame);
    });
  });
}
