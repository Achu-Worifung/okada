// The rider's verification dashboard shows when each document expires and the
// backend reminds them as it approaches. Pin the parsing so a wire change can't
// quietly drop the expiry (and with it the "renew to keep riding" nudge).
import 'package:flutter_test/flutter_test.dart';
import 'package:soma/features/verification/domain/verification.dart';

void main() {
  test('a document carries its expiry when the backend sets one', () {
    final doc = RiderDocument.fromJson({
      'id': 'd1',
      'type': 'license',
      'status': 'approved',
      'note': null,
      'expires_at': '2026-12-31T00:00:00Z',
    });
    expect(doc.expiresAt, isNotNull);
    expect(doc.expiresAt!.year, 2026);
    expect(doc.expiresAt!.month, 12);
  });

  test('a document with no expiry parses to null', () {
    final doc = RiderDocument.fromJson({
      'id': 'd1',
      'type': 'selfie',
      'status': 'approved',
      'note': null,
    });
    expect(doc.expiresAt, isNull);
  });
}
