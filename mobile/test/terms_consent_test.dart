// The sign-up terms gate is a liability control, not decoration: a user must
// be shown — and recorded as accepting — a specific version of the terms
// before they get an account. These pin the two halves that make that true:
// the gate re-prompts whenever the shipped version moves, and the shipped
// terms actually carry the risk-shifting spine.
import 'package:flutter_test/flutter_test.dart';
import 'package:soma/features/auth/domain/auth_entities.dart';
import 'package:soma/features/auth/presentation/auth_controller.dart';
import 'package:soma/features/support/domain/legal_content.dart';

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
      expect(termsVersion, '2026-08-05');
      expect(termsOfService.updated, contains('2026'));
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
}
