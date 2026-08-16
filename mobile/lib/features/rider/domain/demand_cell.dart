import 'package:google_maps_flutter/google_maps_flutter.dart';

/// How busy a cell is. Banded by the backend, never re-derived here — two
/// clients picking their own thresholds would send riders to different places
/// off the same numbers.
enum DemandLevel {
  low,
  medium,
  high;

  static DemandLevel fromWire(String? value) => switch (value) {
    'high' => DemandLevel.high,
    'medium' => DemandLevel.medium,
    _ => DemandLevel.low,
  };
}

/// One place-and-hour the platform has history for, as returned by
/// `GET /demand/heatmap`.
class DemandCell {
  const DemandCell({
    required this.geohash,
    required this.center,
    required this.bounds,
    required this.score,
    required this.level,
    required this.sampleCount,
    required this.unmetCount,
    required this.avgFare,
  });

  final String geohash;
  final LatLng center;

  /// The box to shade. Sent by the backend so the app never needs a geohash
  /// decoder of its own.
  final LatLngBounds bounds;

  /// 0–1, normalised against the busiest cell in this same hour.
  final double score;
  final DemandLevel level;

  /// Deliveries booked here in this hour across the history window, and how
  /// many of those never found a rider — the honest counts behind the shading.
  final int sampleCount;
  final int unmetCount;
  final double avgFare;

  factory DemandCell.fromJson(Map<String, dynamic> json) {
    final box = json['bounds'] as Map<String, dynamic>;
    return DemandCell(
      geohash: json['geohash'] as String,
      center: LatLng(
        (json['center_lat'] as num).toDouble(),
        (json['center_lng'] as num).toDouble(),
      ),
      bounds: LatLngBounds(
        southwest: LatLng(
          (box['south'] as num).toDouble(),
          (box['west'] as num).toDouble(),
        ),
        northeast: LatLng(
          (box['north'] as num).toDouble(),
          (box['east'] as num).toDouble(),
        ),
      ),
      score: (json['score'] as num).toDouble(),
      level: DemandLevel.fromWire(json['level'] as String?),
      sampleCount: (json['sample_count'] as num?)?.toInt() ?? 0,
      unmetCount: (json['unmet_count'] as num?)?.toInt() ?? 0,
      avgFare: (json['avg_fare'] as num?)?.toDouble() ?? 0,
    );
  }
}

/// The busy-areas picture for one hour around one point.
class DemandHeatmap {
  const DemandHeatmap({
    required this.slotAt,
    required this.hour,
    required this.cells,
  });

  /// The hour these cells describe — the future hour when a horizon was asked
  /// for, so the app labels what it is showing rather than always saying "now".
  final DateTime slotAt;
  final int hour;
  final List<DemandCell> cells;

  bool get isEmpty => cells.isEmpty;

  /// The busiest cell's score, so the overlay can scale against what's actually
  /// on screen. The backend normalises against the whole slot, which may peak
  /// outside the radius the rider is looking at — without this, a rider whose
  /// area is uniformly middling would see a uniformly faint map.
  double get peakScore =>
      cells.fold<double>(0, (best, c) => c.score > best ? c.score : best);

  factory DemandHeatmap.fromJson(Map<String, dynamic> json) => DemandHeatmap(
    slotAt: DateTime.parse(json['slot_at'] as String).toLocal(),
    hour: (json['hour'] as num).toInt(),
    cells: (json['cells'] as List<dynamic>? ?? [])
        .map((e) => DemandCell.fromJson(e as Map<String, dynamic>))
        .toList(),
  );
}
