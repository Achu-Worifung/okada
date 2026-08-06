import 'package:dio/dio.dart';

import '../domain/auth_entities.dart';

/// Thin HTTP data source for the auth + user endpoints.
class AuthApi {
  AuthApi(this._dio);

  final Dio _dio;

  Future<void> requestOtp(String phone) =>
      _dio.post<void>('/auth/otp/request', data: {'phone': phone});

  Future<AuthSession> verifyOtp(String phone, String code) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/auth/otp/verify',
      data: {'phone': phone, 'code': code},
    );
    return AuthSession.fromJson(response.data!);
  }

  Future<AppUser> me() async {
    final response = await _dio.get<Map<String, dynamic>>('/users/me');
    return AppUser.fromJson(response.data!);
  }

  Future<AppUser> updateMe({String? name, UserRole? role}) async {
    final response = await _dio.patch<Map<String, dynamic>>(
      '/users/me',
      data: {
        if (name != null) 'name': name,
        if (role != null) 'role': role.name,
      },
    );
    return AppUser.fromJson(response.data!);
  }

  Future<AppUser> acceptTerms(String version) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/users/me/terms',
      data: {'version': version},
    );
    return AppUser.fromJson(response.data!);
  }

  Future<void> deleteMe() => _dio.delete<void>('/users/me');
}
