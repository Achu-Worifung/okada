import 'auth_entities.dart';

/// Authentication operations the presentation layer depends on (the UI talks to
/// this abstraction, never to Dio).
abstract interface class AuthRepository {
  Future<void> requestOtp(String phone);

  Future<AuthSession> verifyOtp(String phone, String code);

  Future<AppUser> currentUser();

  Future<AppUser> updateProfile({String? name, UserRole? role});

  Future<void> deleteAccount();
}
