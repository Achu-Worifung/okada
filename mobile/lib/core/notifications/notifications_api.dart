import 'package:dio/dio.dart';

/// HTTP data source for registering this device's FCM push token.
class NotificationsApi {
  NotificationsApi(this._dio);

  final Dio _dio;

  Future<void> registerDevice(String token, String platform) async {
    await _dio.post<void>(
      '/devices/register',
      data: {'token': token, 'platform': platform},
    );
  }
}
