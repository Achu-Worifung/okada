import 'package:dio/dio.dart';

import '../domain/entities.dart';

/// HTTP data source for place search/resolution.
class PlacesApi {
  PlacesApi(this._dio);

  final Dio _dio;

  Future<List<PlaceSuggestion>> autocomplete(String query) async {
    final response = await _dio.get<List<dynamic>>(
      '/places/autocomplete',
      queryParameters: {'q': query},
    );
    return (response.data ?? [])
        .map((e) => PlaceSuggestion.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<GeoPlace> resolve(String placeId) async {
    final response = await _dio.get<Map<String, dynamic>>(
      '/places/resolve',
      queryParameters: {'place_id': placeId},
    );
    return GeoPlace.fromJson(response.data!);
  }

  /// The road polyline between two points as ordered `[lat, lng]` pairs.
  Future<List<List<double>>> route(
    double originLat,
    double originLng,
    double destLat,
    double destLng,
  ) async {
    final response = await _dio.get<Map<String, dynamic>>(
      '/places/route',
      queryParameters: {
        'origin_lat': originLat,
        'origin_lng': originLng,
        'dest_lat': destLat,
        'dest_lng': destLng,
      },
    );
    final points = (response.data!['points'] as List);
    return points
        .map<List<double>>(
          (p) => [(p['lat'] as num).toDouble(), (p['lng'] as num).toDouble()],
        )
        .toList();
  }
}
