import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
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
  const AuthState({this.user, this.initializing = false});

  final AppUser? user;
  final bool initializing;

  bool get isAuthenticated => user != null;

  AuthState copyWith({AppUser? user, bool? initializing, bool clearUser = false}) => AuthState(
        user: clearUser ? null : (user ?? this.user),
        initializing: initializing ?? this.initializing,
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
      state = AuthState(user: user);
    } catch (_) {
      await ref.read(tokenStorageProvider).clear();
      state = const AuthState(initializing: false);
    }
  }

  Future<void> requestOtp(String phone) => _repo.requestOtp(phone);

  Future<void> verifyOtp(String phone, String code) async {
    final session = await _repo.verifyOtp(phone, code);
    state = AuthState(user: session.user);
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
