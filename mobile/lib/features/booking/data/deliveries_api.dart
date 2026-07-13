import 'package:dio/dio.dart';

import '../domain/entities.dart';

/// HTTP data source for pricing and deliveries.
class DeliveriesApi {
  DeliveriesApi(this._dio);

  final Dio _dio;

  Future<Fare> quoteByCoords(
    double pickupLat,
    double pickupLng,
    double dropoffLat,
    double dropoffLng,
  ) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/pricing/quote/coords',
      data: {
        'pickup_lat': pickupLat,
        'pickup_lng': pickupLng,
        'dropoff_lat': dropoffLat,
        'dropoff_lng': dropoffLng,
      },
    );
    return Fare.fromJson(response.data!);
  }

  Future<Delivery> create(Map<String, dynamic> payload) async {
    final response = await _dio.post<Map<String, dynamic>>('/deliveries', data: payload);
    return Delivery.fromJson(response.data!);
  }

  Future<Delivery> getById(String id) async {
    final response = await _dio.get<Map<String, dynamic>>('/deliveries/$id');
    return Delivery.fromJson(response.data!);
  }

  Future<List<Delivery>> list() async {
    final response = await _dio.get<List<dynamic>>('/deliveries');
    return (response.data ?? [])
        .map((e) => Delivery.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Advances a delivery's lifecycle (rider action; also drives the demo).
  Future<Delivery> updateStatus(String id, String status) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/deliveries/$id/status',
      data: {'status': status},
    );
    return Delivery.fromJson(response.data!);
  }

  /// Cancels a delivery via the dedicated, sender-checked endpoint.
  Future<Delivery> cancel(String id) async {
    final response =
        await _dio.post<Map<String, dynamic>>('/deliveries/$id/cancel');
    return Delivery.fromJson(response.data!);
  }

  /// Marks one package delivered via the unauthorized demo shim (debug builds
  /// only — drives the tracking screen's "Advance status" control without a
  /// real assigned rider). Real rider actions go through
  /// `RiderApi.deliverPackage`. Returns the whole trip, whose status
  /// auto-completes once every package is delivered.
  Future<Delivery> deliverPackage(String deliveryId, String packageId) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/deliveries/$deliveryId/packages/$packageId/status',
      data: {'status': 'delivered'},
    );
    return Delivery.fromJson(response.data!);
  }
}
