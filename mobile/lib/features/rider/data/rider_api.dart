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

  /// Advance the assigned job (picked_up → in_transit → delivered).
  Future<Delivery> advance(String deliveryId, DeliveryStatus next) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/deliveries/$deliveryId/status',
      data: {'status': next.wire},
    );
    return Delivery.fromJson(response.data!);
  }

  /// The rider's current in-progress job, if any — lets the active-job screen
  /// re-hydrate after a cold restart instead of relying solely on the router
  /// `extra` handed off at accept time. Null when there's nothing in progress.
  Future<Delivery?> getActiveJob() async {
    try {
      final response =
          await _dio.get<Map<String, dynamic>>('/riders/deliveries/active');
      return Delivery.fromJson(response.data!);
    } on DioException catch (e) {
      if (e.response?.statusCode == 404) return null;
      rethrow;
    }
  }

  /// The rider's completed job history (earnings screen).
  Future<List<Delivery>> deliveryHistory() async {
    final response = await _dio.get<List<dynamic>>('/riders/deliveries');
    return (response.data ?? [])
        .map((e) => Delivery.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Lifetime completed-delivery count and total fare earned.
  Future<RiderEarnings> earnings() async {
    final response = await _dio.get<Map<String, dynamic>>('/riders/earnings');
    return RiderEarnings.fromJson(response.data!);
  }
}

class RiderEarnings {
  const RiderEarnings({required this.completedDeliveries, required this.totalEarned});

  final int completedDeliveries;
  final double totalEarned;

  factory RiderEarnings.fromJson(Map<String, dynamic> json) => RiderEarnings(
        completedDeliveries: (json['completed_deliveries'] as num).toInt(),
        totalEarned: (json['total_earned'] as num).toDouble(),
      );
}
