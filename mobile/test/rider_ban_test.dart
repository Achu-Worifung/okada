// A banned rider is a liability control: the backend refuses to put them on the
// road, and the app reads these fields off the profile to tell them why instead
// of leaving them at a silent refusal. Pin the parsing so a wire change can't
// quietly drop the ban on the floor.
import 'package:flutter_test/flutter_test.dart';
import 'package:soma/features/auth/domain/auth_entities.dart';

void main() {
  test('a banned profile carries the ban and its reason', () {
    final user = AppUser.fromJson({
      'id': 'u1',
      'phone': '+233240000000',
      'role': 'rider',
      'name': 'Kofi',
      'is_banned': true,
      'ban_reason': 'Reckless riding reported',
    });
    expect(user.isBanned, isTrue);
    expect(user.banReason, 'Reckless riding reported');
  });

  test('an ordinary profile defaults to not-banned', () {
    final user = AppUser.fromJson({
      'id': 'u1',
      'phone': '+233240000000',
      'role': 'rider',
    });
    expect(user.isBanned, isFalse);
    expect(user.banReason, isNull);
  });
}
