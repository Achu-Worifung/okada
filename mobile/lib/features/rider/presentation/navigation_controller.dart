import 'dart:math';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../core/providers/providers.dart';
import '../../booking/presentation/booking_controller.dart';

/// Where the rider is currently navigating to. A value type so the family key
/// compares by lat/lng and the same target reuses one navigation session.
typedef NavTarget = ({double lat, double lng});

/// A live navigation route: the road [polyline] from the rider's current
/// position to the target, their latest [position], and how many times we've
/// had to recompute the line after a wrong turn ([reroutes]).
class NavRoute {
  const NavRoute({
    required this.polyline,
    this.position,
    this.reroutes = 0,
  });

  final List<LatLng> polyline;
  final LatLng? position;
  final int reroutes;
}

/// Distance past which the rider is treated as "off route" and the line is
/// recomputed from their new position. Wide enough to absorb GPS jitter and
/// ordinary road width, tight enough to catch a genuine wrong turn.
const _offRouteMeters = 50.0;

/// Live turn-by-turn routing for the rider: it streams their GPS, draws the
/// road route to [target], and — the point of this provider — recomputes that
/// route from the rider's current position whenever a wrong turn carries them
/// more than [_offRouteMeters] off the drawn line. The family key is the
/// target, so advancing from pickup to dropoff spins up a fresh session and the
/// stale route is dropped automatically.
final navigationProvider = StreamProvider.autoDispose
    .family<NavRoute, NavTarget>((ref, target) async* {
  final dest = LatLng(target.lat, target.lng);
  final places = ref.read(placesApiProvider);

  Future<List<LatLng>> fetchRoute(LatLng from) async {
    try {
      final coords = await places.route(
        from.latitude,
        from.longitude,
        dest.latitude,
        dest.longitude,
      );
      final points = coords.map((c) => LatLng(c[0], c[1])).toList();
      return points.length >= 2 ? points : [from, dest];
    } catch (_) {
      // A failed fetch shouldn't strand the rider — fall back to a straight
      // line so the map still shows *a* route until the next fix re-tries.
      return [from, dest];
    }
  }

  List<LatLng>? route;
  var reroutes = 0;

  await for (final here in ref
      .read(locationServiceProvider)
      .positionStream()) {
    if (route == null) {
      // First fix: draw the initial route from where the rider actually is.
      route = await fetchRoute(here);
    } else if (_distanceToPolyline(here, route) > _offRouteMeters) {
      // Wrong turn — the rider has drifted off the line. Recompute from here.
      route = await fetchRoute(here);
      reroutes++;
    }
    yield NavRoute(polyline: route, position: here, reroutes: reroutes);
  }
});

/// Metres from [p] to the nearest point anywhere on the polyline [line].
double _distanceToPolyline(LatLng p, List<LatLng> line) {
  var best = double.infinity;
  for (var i = 0; i < line.length - 1; i++) {
    final d = _distanceToSegment(p, line[i], line[i + 1]);
    if (d < best) best = d;
  }
  return best == double.infinity ? 0 : best;
}

const _earthRadius = 6371000.0; // metres

/// Metres from point [p] to the segment [a]–[b], via a local equirectangular
/// projection. Accurate at the city scale where a road network lives, and far
/// cheaper than repeated great-circle maths across a whole polyline.
double _distanceToSegment(LatLng p, LatLng a, LatLng b) {
  final latRef = p.latitude * pi / 180;
  double x(LatLng q) => _earthRadius * (q.longitude * pi / 180) * cos(latRef);
  double y(LatLng q) => _earthRadius * (q.latitude * pi / 180);

  final px = x(p), py = y(p);
  final ax = x(a), ay = y(a);
  final bx = x(b), by = y(b);
  final dx = bx - ax, dy = by - ay;

  final lenSq = dx * dx + dy * dy;
  var t = lenSq == 0 ? 0.0 : ((px - ax) * dx + (py - ay) * dy) / lenSq;
  t = t.clamp(0.0, 1.0);

  final cx = ax + t * dx, cy = ay + t * dy;
  return sqrt((px - cx) * (px - cx) + (py - cy) * (py - cy));
}
