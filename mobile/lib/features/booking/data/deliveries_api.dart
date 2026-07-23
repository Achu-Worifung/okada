import 'dart:typed_data';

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

  /// Books a (possibly multi-drop) order. The backend keeps drops heading the
  /// same way on one rider and splits divergent ones across riders.
  Future<Order> createOrder(Map<String, dynamic> payload) async {
    final response =
        await _dio.post<Map<String, dynamic>>('/deliveries/order', data: payload);
    return Order.fromJson(response.data!);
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

  /// The rider's proof-of-delivery photo bytes (photo-verified deliveries).
  Future<Uint8List> proofPhoto(String id) async {
    final response = await _dio.get<List<int>>(
      '/deliveries/$id/proof',
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(response.data!);
  }

  /// A waypoint's proof-of-delivery photo bytes (multi-drop, photo-verified).
  Future<Uint8List> stopProofPhoto(String id, String stopId) async {
    final response = await _dio.get<List<int>>(
      '/deliveries/$id/stops/$stopId/proof',
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(response.data!);
  }

  /// Rates the rider once a delivery is delivered (once per delivery).
  Future<Delivery> rate(String id, int rating, {String? note}) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/deliveries/$id/rating',
      data: {'rating': rating, if (note != null) 'note': note},
    );
    return Delivery.fromJson(response.data!);
  }
}
