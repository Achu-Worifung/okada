import 'package:dio/dio.dart';

import '../../booking/domain/entities.dart';

/// HTTP data source for the rider side: presence, heartbeat, offers and jobs.
class RiderApi {
  RiderApi(this._dio);

  final Dio _dio;

  /// Toggle availability. When going online, seed the current position.
  Future<void> setOnline(bool online, {double? lat, double? lng}) async {
    await _dio.post<Map<String, dynamic>>(
      '/riders/online',
      data: {'is_online': online, 'current_lat': lat, 'current_lng': lng},
    );
  }

  /// Periodic position ping while online (also feeds the sender's live map).
  Future<void> heartbeat(double lat, double lng) async {
    await _dio.post<void>('/riders/location', data: {'lat': lat, 'lng': lng});
  }

  /// Accept an offer — atomically wins the job and returns the assigned delivery.
  Future<Delivery> acceptOffer(String deliveryId) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/offers/$deliveryId/accept',
    );
    return Delivery.fromJson(response.data!);
  }

  Future<void> declineOffer(String deliveryId) async {
    await _dio.post<void>('/riders/offers/$deliveryId/decline');
  }

  /// Advance the assigned job (accepted → picked_up).
  Future<Delivery> advance(String deliveryId, DeliveryStatus next) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/deliveries/$deliveryId/status',
      data: {'status': next.wire},
    );
    return Delivery.fromJson(response.data!);
  }

  /// Marks one package delivered at its drop-off. The trip auto-completes
  /// once every package on it has been delivered.
  Future<Delivery> deliverPackage(String deliveryId, String packageId) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/deliveries/$deliveryId/packages/$packageId/status',
      data: {'status': 'delivered'},
    );
    return Delivery.fromJson(response.data!);
  }
}
