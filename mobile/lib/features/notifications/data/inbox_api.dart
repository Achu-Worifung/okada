import 'package:dio/dio.dart';

import '../domain/app_notification.dart';

/// HTTP data source for the notification inbox.
class InboxApi {
  InboxApi(this._dio);

  final Dio _dio;

  Future<Inbox> fetch() async {
    final response = await _dio.get<Map<String, dynamic>>('/notifications');
    return Inbox.fromJson(response.data!);
  }

  Future<void> markAllRead() async {
    await _dio.post<void>('/notifications/read');
  }
}
