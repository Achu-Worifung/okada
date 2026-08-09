import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Remembers that someone has said they want to ride, from the moment they tap
/// "Become a rider" until they either start verification or back out.
///
/// The flag exists because the intent has to cross the sign-in boundary, and a
/// query parameter can't. Once `verifyOtp` lands, the router's redirect takes
/// over and drives terms → name → permissions from [AuthState]; anything hung
/// off the *location* is discarded on the first redirect. So the intent lives
/// in state the redirect can read, and this is where that state survives.
///
/// It is **persisted**, not held in memory, for the same reason
/// [TermsProgressStorage] is: this app's users are on cheap phones with
/// aggressive memory pressure, and being backgrounded halfway through sign-up
/// is ordinary rather than exceptional. Losing the flag there would silently
/// drop a would-be rider into the sender app — exactly the bug this flow
/// exists to fix, just moved somewhere harder to see.
class RiderIntentStorage {
  RiderIntentStorage([FlutterSecureStorage? storage])
      : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'soma_rider_intent_pending';
  final FlutterSecureStorage _storage;

  Future<bool> isPending() async => await _storage.read(key: _key) == 'true';

  Future<void> markPending() => _storage.write(key: _key, value: 'true');

  Future<void> clear() => _storage.delete(key: _key);
}
