import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
import '../../support/domain/legal_content.dart';
import '../data/auth_api.dart';
import '../data/auth_repository_impl.dart';
import '../domain/auth_entities.dart';
import '../domain/auth_repository.dart';

/// DI wiring for the auth feature.
final authApiProvider = Provider<AuthApi>((ref) => AuthApi(ref.read(dioProvider)));

final authRepositoryProvider = Provider<AuthRepository>(
  (ref) => AuthRepositoryImpl(
    api: ref.read(authApiProvider),
    tokenStorage: ref.read(tokenStorageProvider),
  ),
);

/// Session state exposed to the router and the UI.
class AuthState {
  const AuthState({
    this.user,
    this.initializing = false,
    this.needsOnboarding = false,
  });

  final AppUser? user;
  final bool initializing;

  /// True once authenticated but before the one-time permission onboarding is
  /// done. The router uses this to detour new sessions through `/onboarding`.
  final bool needsOnboarding;

  bool get isAuthenticated => user != null;

  /// True while the signed-in user hasn't accepted the current Terms of
  /// Service. The router detours these sessions through `/onboarding/terms`
  /// first — ahead of the name and permission steps — so consent is the very
  /// first thing a new (or newly re-termed) account does. Re-prompts existing
  /// users whenever [termsVersion] is bumped.
  bool get needsTerms =>
      user != null && user!.termsAcceptedVersion != termsVersion;

  /// True while the signed-in user hasn't told us their name yet. The router
  /// detours these sessions through `/onboarding/name` before anything else.
  bool get needsProfile =>
      user != null && (user!.name == null || user!.name!.trim().isEmpty);

  AuthState copyWith({
    AppUser? user,
    bool? initializing,
    bool? needsOnboarding,
    bool clearUser = false,
  }) =>
      AuthState(
        user: clearUser ? null : (user ?? this.user),
        initializing: initializing ?? this.initializing,
        needsOnboarding: needsOnboarding ?? this.needsOnboarding,
      );
}

/// Owns authentication: bootstraps a stored session and handles OTP login.
class AuthController extends Notifier<AuthState> {
  AuthRepository get _repo => ref.read(authRepositoryProvider);

  @override
  AuthState build() {
    _bootstrap();
    return const AuthState(initializing: true);
  }

  Future<void> _bootstrap() async {
    final token = await ref.read(tokenStorageProvider).read();
    if (token == null) {
      state = const AuthState(initializing: false);
      return;
    }
    try {
      final user = await _repo.currentUser();
      final onboarded = await ref.read(onboardingStorageProvider).isComplete();
      state = AuthState(user: user, needsOnboarding: !onboarded);
    } catch (_) {
      await ref.read(tokenStorageProvider).clear();
      state = const AuthState(initializing: false);
    }
  }

  Future<void> requestOtp(String phone) => _repo.requestOtp(phone);

  Future<void> verifyOtp(String phone, String code) async {
    final session = await _repo.verifyOtp(phone, code);
    final onboarded = await ref.read(onboardingStorageProvider).isComplete();
    state = AuthState(user: session.user, needsOnboarding: !onboarded);
  }

  /// Marks the permission onboarding as done, releasing the router detour.
  Future<void> completeOnboarding() async {
    await ref.read(onboardingStorageProvider).markComplete();
    state = state.copyWith(needsOnboarding: false);
  }

  /// Records that the user accepted the current terms. Updating the user flips
  /// [AuthState.needsTerms] and the router redirect carries them to the next
  /// sign-up step.
  Future<void> acceptTerms() async {
    final user = await _repo.acceptTerms(termsVersion);
    state = state.copyWith(user: user);
  }

  Future<void> updateProfile({String? name, UserRole? role}) async {
    final user = await _repo.updateProfile(name: name, role: role);
    state = state.copyWith(user: user);
  }

  Future<void> logout() async {
    await ref.read(tokenStorageProvider).clear();
    state = const AuthState();
  }

  Future<void> deleteAccount() async {
    await _repo.deleteAccount();
    await ref.read(tokenStorageProvider).clear();
    state = const AuthState();
  }
}

final authControllerProvider =
    NotifierProvider<AuthController, AuthState>(AuthController.new);
