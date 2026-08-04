import 'package:dio/dio.dart';

import '../domain/dispute.dart';

/// HTTP data source for rider disputes.
class DisputesApi {
  DisputesApi(this._dio);

  final Dio _dio;

  /// Open a dispute about the rider on a delivery.
  Future<Dispute> open({
    required String deliveryId,
    required DisputeReason reason,
    required String description,
  }) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/disputes',
      data: {
        'delivery_id': deliveryId,
        'reason': reason.wire,
        'description': description,
      },
    );
    return Dispute.fromJson(response.data!);
  }

  /// The caller's disputes, newest first.
  Future<List<Dispute>> list() async {
    final response = await _dio.get<List<dynamic>>('/disputes');
    return (response.data ?? [])
        .map((e) => Dispute.fromJson(e as Map<String, dynamic>))
        .toList();
  }
}
