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
    this.termsAcceptedVersion,
    this.isBanned = false,
    this.banReason,
  });

  final String id;
  final String phone;
  final UserRole role;
  final String? name;
  final String? avatarInitial;

  /// The Terms of Service version this user last accepted, or null if they
  /// never have. The sign-up consent gate compares it against the version the
  /// app ships ([termsVersion]) to decide whether to (re-)prompt.
  final String? termsAcceptedVersion;

  /// True when an operator has banned this account from riding. A banned rider
  /// can't go online or accept jobs — the backend enforces it; the app reads
  /// this to tell them why instead of leaving them at a silent refusal.
  final bool isBanned;

  /// Why they were banned, shown to the rider. Null when not banned.
  final String? banReason;

  String get displayInitial =>
      avatarInitial ?? (name?.isNotEmpty == true ? name![0].toUpperCase() : 'S');

  factory AppUser.fromJson(Map<String, dynamic> json) => AppUser(
        id: json['id'] as String,
        phone: json['phone'] as String,
        role: UserRole.fromString(json['role'] as String),
        name: json['name'] as String?,
        avatarInitial: json['avatar_initial'] as String?,
        termsAcceptedVersion: json['terms_accepted_version'] as String?,
        isBanned: json['is_banned'] as bool? ?? false,
        banReason: json['ban_reason'] as String?,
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
