import 'auth_entities.dart';

/// Authentication operations the presentation layer depends on (the UI talks to
/// this abstraction, never to Dio).
abstract interface class AuthRepository {
  Future<void> requestOtp(String phone);

  Future<AuthSession> verifyOtp(String phone, String code);

  Future<AppUser> currentUser();

  Future<AppUser> updateProfile({String? name, UserRole? role});

  /// Records the user's acceptance of a Terms of Service [version], returning
  /// the refreshed profile (with the acceptance stamped on it).
  Future<AppUser> acceptTerms(String version);

  Future<void> deleteAccount();
}
