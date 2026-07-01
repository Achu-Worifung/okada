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
}
