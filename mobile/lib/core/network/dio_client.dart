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
    String? code;
    String? message;
    if (data is Map && data['error'] is Map) {
      final env = data['error'] as Map;
      message = env['message'] as String?;
      code = env['code'] as String?;
    }
    return error.copyWith(
      error: ApiException(
        message ?? transportMessage(error.type),
        code: code,
        statusCode: error.response?.statusCode,
      ),
    );
  }
}

/// What we say when the request never reached the server. Senders are on
/// intermittent, expensive mobile data, so these are the ordinary case rather
/// than the edge — each one names what happened and what to do about it,
/// instead of collapsing into a single shrug.
String transportMessage(DioExceptionType type) => switch (type) {
      DioExceptionType.connectionTimeout ||
      DioExceptionType.sendTimeout ||
      DioExceptionType.receiveTimeout =>
        'That took too long. Check your connection and try again.',
      DioExceptionType.connectionError =>
        "Can't reach OkadaDrop right now — you may be offline.",
      DioExceptionType.badCertificate =>
        "Couldn't verify a secure connection. Try again on another network.",
      DioExceptionType.cancel => 'Cancelled.',
      _ => genericErrorMessage,
    };

/// The last resort. Deliberately not the exception's own text: a thrown
/// SocketException or FormatException stringifies to host names, errno values
/// and stack detail, and this string is rendered straight into a SnackBar.
const genericErrorMessage = 'Something went wrong. Please try again.';

/// Unwraps the [ApiException] carried by a thrown [DioException].
ApiException asApiException(Object error) {
  if (error is ApiException) return error;
  if (error is DioException) {
    if (error.error is ApiException) return error.error as ApiException;
    // A Dio failure that bypassed the interceptor (e.g. thrown by a caller's
    // own client) still deserves the typed copy rather than the raw toString.
    return ApiException(transportMessage(error.type));
  }
  return const ApiException(genericErrorMessage);
}
