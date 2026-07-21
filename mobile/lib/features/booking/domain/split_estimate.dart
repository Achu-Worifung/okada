import 'dart:math';

/// A client-side preview of how the backend will group a multi-drop order into
/// riders — mirrors the server's direction clustering so the booking flow can
/// say "this will go out as 2 riders" before submitting. It's an estimate; the
/// server makes the authoritative decision at checkout.
///
/// Same heuristic as the backend: take the bearing from the pickup to each drop,
/// sort them around the circle, and cut wherever there's a wide empty gap.

/// Minimum empty angular gap (degrees) between drop clusters to split riders.
const double _splitGapDeg = 90.0;

double _bearingDeg(double fromLat, double fromLng, double toLat, double toLng) {
  final p1 = fromLat * pi / 180;
  final p2 = toLat * pi / 180;
  final dLng = (toLng - fromLng) * pi / 180;
  final y = sin(dLng) * cos(p2);
  final x = cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(dLng);
  return (atan2(y, x) * 180 / pi + 360) % 360;
}

/// How many riders a set of drops (each `[lat, lng]`) from a pickup would take:
/// 1 when they share a direction, more when they diverge.
int estimateRiderCount(
  double pickupLat,
  double pickupLng,
  List<List<double>> drops,
) {
  final n = drops.length;
  if (n <= 1) return n == 0 ? 0 : 1;

  final angles = [
    for (final d in drops) _bearingDeg(pickupLat, pickupLng, d[0], d[1]),
  ]..sort();

  var bigGaps = 0;
  for (var k = 0; k < n; k++) {
    final next = k + 1 == n ? angles[0] + 360 : angles[k + 1];
    if (next - angles[k] >= _splitGapDeg) bigGaps++;
  }
  // One unavoidable "empty back" gap means a single coherent arc → one rider;
  // additional wide gaps each start another group.
  return bigGaps <= 1 ? 1 : bigGaps;
}
