import '../../../core/storage/token_storage.dart';
import '../domain/auth_entities.dart';
import '../domain/auth_repository.dart';
import 'auth_api.dart';

/// Concrete [AuthRepository] — coordinates the API and token persistence.
class AuthRepositoryImpl implements AuthRepository {
  AuthRepositoryImpl({required AuthApi api, required TokenStorage tokenStorage})
      : _api = api,
        _tokenStorage = tokenStorage;

  final AuthApi _api;
  final TokenStorage _tokenStorage;

  @override
  Future<void> requestOtp(String phone) => _api.requestOtp(phone);

  @override
  Future<AuthSession> verifyOtp(String phone, String code) async {
    final session = await _api.verifyOtp(phone, code);
    await _tokenStorage.write(session.accessToken);
    return session;
  }

  @override
  Future<AppUser> currentUser() => _api.me();

  @override
  Future<AppUser> updateProfile({String? name, UserRole? role}) =>
      _api.updateMe(name: name, role: role);

  @override
  Future<AppUser> acceptTerms(String version) => _api.acceptTerms(version);

  @override
  Future<void> deleteAccount() => _api.deleteMe();
}
