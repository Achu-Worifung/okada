import 'package:dio/dio.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

/// A rider currently online near the user, as returned by `GET /riders/nearby`.
class NearbyRider {
  const NearbyRider({
    required this.userId,
    required this.position,
    required this.distanceKm,
    required this.etaMin,
  });

  final String userId;
  final LatLng position;
  final double distanceKm;
  final int etaMin;

  factory NearbyRider.fromJson(Map<String, dynamic> json) => NearbyRider(
    userId: json['user_id'] as String,
    position: LatLng(
      (json['lat'] as num).toDouble(),
      (json['lng'] as num).toDouble(),
    ),
    distanceKm: (json['distance_km'] as num).toDouble(),
    etaMin: (json['eta_min'] as num).toInt(),
  );
}

/// HTTP data source for the ambient "riders near you" map layer.
class NearbyRidersApi {
  NearbyRidersApi(this._dio);

  final Dio _dio;

  Future<List<NearbyRider>> nearby(
    double lat,
    double lng, {
    double radiusKm = 5,
    int limit = 20,
  }) async {
    final response = await _dio.get<List<dynamic>>(
      '/riders/nearby',
      queryParameters: {
        'lat': lat,
        'lng': lng,
        'radius_km': radiusKm,
        'limit': limit,
      },
    );
    return (response.data ?? [])
        .map((e) => NearbyRider.fromJson(e as Map<String, dynamic>))
        .toList();
  }
}
