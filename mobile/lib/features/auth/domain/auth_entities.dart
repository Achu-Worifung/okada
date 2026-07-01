/// Roles a user can act as. Mirrors the backend `UserRole` enum.
enum UserRole {
  sender,
  rider;

  static UserRole fromString(String value) =>
      UserRole.values.firstWhere((r) => r.name == value, orElse: () => UserRole.sender);
}

/// The authenticated user (domain entity — framework-agnostic).
class AppUser {
  const AppUser({
    required this.id,
    required this.phone,
    required this.role,
    this.name,
    this.avatarInitial,
  });

  final String id;
  final String phone;
  final UserRole role;
  final String? name;
  final String? avatarInitial;

  String get displayInitial =>
      avatarInitial ?? (name?.isNotEmpty == true ? name![0].toUpperCase() : 'S');

  factory AppUser.fromJson(Map<String, dynamic> json) => AppUser(
        id: json['id'] as String,
        phone: json['phone'] as String,
        role: UserRole.fromString(json['role'] as String),
        name: json['name'] as String?,
        avatarInitial: json['avatar_initial'] as String?,
      );
}

/// Result of a successful OTP verification.
class AuthSession {
  const AuthSession({required this.accessToken, required this.user});

  final String accessToken;
  final AppUser user;

  factory AuthSession.fromJson(Map<String, dynamic> json) => AuthSession(
        accessToken: json['access_token'] as String,
        user: AppUser.fromJson(json['user'] as Map<String, dynamic>),
      );
}
