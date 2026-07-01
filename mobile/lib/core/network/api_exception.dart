/// A normalised error surfaced to the UI, mapped from the backend's error
/// envelope (`{error: {code, message}}`) or transport failures.
class ApiException implements Exception {
  const ApiException(this.message, {this.code, this.statusCode});

  final String message;
  final String? code;
  final int? statusCode;

  bool get isUnauthorized => statusCode == 401;

  @override
  String toString() => 'ApiException($statusCode, $code): $message';
}
