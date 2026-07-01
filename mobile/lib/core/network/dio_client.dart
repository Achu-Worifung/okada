import 'package:dio/dio.dart';

import '../config/app_config.dart';
import '../storage/token_storage.dart';
import 'api_exception.dart';

/// Builds the single configured [Dio] instance.
///
/// One interceptor attaches the bearer token; another converts every failure
/// into an [ApiException] so repositories and the UI never touch [DioException].
class DioClient {
  static Dio create(TokenStorage tokenStorage) {
    final dio = Dio(
      BaseOptions(
        baseUrl: AppConfig.apiBaseUrl,
        connectTimeout: const Duration(seconds: 15),
        receiveTimeout: const Duration(seconds: 15),
        contentType: Headers.jsonContentType,
      ),
    );

    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final token = await tokenStorage.read();
          if (token != null) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          handler.next(options);
        },
        onError: (error, handler) => handler.reject(_toApiError(error)),
      ),
    );

    return dio;
  }

  static DioException _toApiError(DioException error) {
    final data = error.response?.data;
    String message = 'Something went wrong. Please try again.';
    String? code;
    if (data is Map && data['error'] is Map) {
      final env = data['error'] as Map;
      message = (env['message'] as String?) ?? message;
      code = env['code'] as String?;
    }
    return error.copyWith(
      error: ApiException(
        message,
        code: code,
        statusCode: error.response?.statusCode,
      ),
    );
  }
}

/// Unwraps the [ApiException] carried by a thrown [DioException].
ApiException asApiException(Object error) {
  if (error is ApiException) return error;
  if (error is DioException && error.error is ApiException) {
    return error.error as ApiException;
  }
  return ApiException(error.toString());
}
