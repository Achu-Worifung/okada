import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Remembers whether the user has completed the one-time permission
/// onboarding, so returning users skip straight to the home screen.
class OnboardingStorage {
  OnboardingStorage([FlutterSecureStorage? storage])
      : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'soma_onboarding_complete';
  final FlutterSecureStorage _storage;

  Future<bool> isComplete() async =>
      await _storage.read(key: _key) == 'true';

  Future<void> markComplete() => _storage.write(key: _key, value: 'true');
}
