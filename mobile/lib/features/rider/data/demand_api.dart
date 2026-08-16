import 'package:dio/dio.dart';

import '../domain/demand_cell.dart';

/// HTTP data source for the rider's busy-areas overlay (`GET /demand/heatmap`).
class DemandApi {
  DemandApi(this._dio);

  final Dio _dio;

  /// Where deliveries usually come from around [lat]/[lng].
  ///
  /// [horizonH] shifts the answer forward from now, so a rider can see where to
  /// be when their current ride ends rather than only where work is this minute.
  Future<DemandHeatmap> heatmap(
    double lat,
    double lng, {
    double radiusKm = 8,
    int horizonH = 0,
  }) async {
    final response = await _dio.get<Map<String, dynamic>>(
      '/demand/heatmap',
      queryParameters: {
        'lat': lat,
        'lng': lng,
        'radius_km': radiusKm,
        'horizon_h': horizonH,
      },
    );
    return DemandHeatmap.fromJson(response.data!);
  }
}
