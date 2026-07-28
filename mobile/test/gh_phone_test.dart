import 'package:flutter_test/flutter_test.dart';
import 'package:soma/shared/utils/gh_phone.dart';

void main() {
  group('ghPhoneToE164', () {
    test('plain local digits', () {
      expect(ghPhoneToE164('209876543'), '+233209876543');
    });

    test('strips the trunk zero', () {
      expect(ghPhoneToE164('0209876543'), '+233209876543');
    });

    test('ignores spacing and punctuation', () {
      expect(ghPhoneToE164('020 987 6543'), '+233209876543');
      expect(ghPhoneToE164('020-987-6543'), '+233209876543');
    });

    test('accepts a pasted international number', () {
      expect(ghPhoneToE164('+233 20 987 6543'), '+233209876543');
      expect(ghPhoneToE164('233209876543'), '+233209876543');
    });

    test('keeps a 9-digit local number starting with 233', () {
      // 023x numbers: "233456789" is itself a full local number, not a
      // country code plus 6 digits.
      expect(ghPhoneToE164('233456789'), '+233233456789');
      expect(ghPhoneToE164('0233456789'), '+233233456789');
    });
  });

  group('ghPhoneLocalDigits', () {
    test('round-trips a stored E.164 number into field digits', () {
      expect(ghPhoneLocalDigits('+233209876543'), '209876543');
    });
  });
}
