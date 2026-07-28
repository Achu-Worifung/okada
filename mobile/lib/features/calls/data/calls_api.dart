import 'package:dio/dio.dart';

import '../domain/call_connection.dart';

/// HTTP data source for in-trip masked calling.
///
/// Every call is brokered by the backend, which sets up (or reuses) a proxy
/// session and returns only a masked number — the app never sees, stores, or
/// dials the other party's real number.
class CallsApi {
  CallsApi(this._dio);

  final Dio _dio;

  /// Open (or reuse) a masked bridge to [target] ('sender' | 'rider' |
  /// 'recipient') and return the number to dial. [stopId] selects a specific
  /// drop's recipient on a multi-drop delivery.
  Future<CallConnection> startCall(
    String deliveryId,
    String target, {
    String? stopId,
  }) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/deliveries/$deliveryId/call',
      data: {'target': target, if (stopId != null) 'stop_id': stopId},
    );
    return CallConnection.fromJson(response.data!);
  }

  /// Fallback when a call goes unanswered: ask the backend to text [target] a
  /// nudge from the app's own number (never the caller's).
  Future<void> sendSmsFallback(
    String deliveryId,
    String target, {
    String? stopId,
  }) async {
    await _dio.post<void>(
      '/deliveries/$deliveryId/call/sms',
      data: {'target': target, if (stopId != null) 'stop_id': stopId},
    );
  }
}
