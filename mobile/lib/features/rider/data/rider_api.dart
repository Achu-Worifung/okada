import 'package:dio/dio.dart';

import '../../booking/domain/entities.dart';
import '../domain/rider_earnings.dart';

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

  /// Re-hydrate an assigned job after a cold restart (the sender-only
  /// `GET /deliveries/{id}` 403s a rider, so the rider side has its own route).
  Future<Delivery> getDelivery(String deliveryId) async {
    final response = await _dio.get<Map<String, dynamic>>(
      '/riders/deliveries/$deliveryId',
    );
    return Delivery.fromJson(response.data!);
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

  /// The rider's earnings summary + completed-delivery history.
  Future<RiderEarnings> getEarnings() async {
    final response = await _dio.get<Map<String, dynamic>>('/riders/earnings');
    return RiderEarnings.fromJson(response.data!);
  }

  /// Advance the assigned job (picked_up → in_transit → delivered).
  Future<Delivery> advance(String deliveryId, DeliveryStatus next) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/deliveries/$deliveryId/status',
      data: {'status': next.wire},
    );
    return Delivery.fromJson(response.data!);
  }
}
