import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

/// Reads the device's current position for centering the map. Returns `null`
/// (rather than throwing) whenever location is unavailable — permission denied,
/// services off, or a transient failure — so callers can fall back to a default
/// center. The OS permission is primed during onboarding, but we re-check here
/// because the user may have skipped or revoked it.
class LocationService {
  const LocationService();

  Future<LatLng?> currentLocation() async {
    try {
      if (!await Geolocator.isLocationServiceEnabled()) return null;

      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        return null;
      }

      final position = await Geolocator.getCurrentPosition();
      return LatLng(position.latitude, position.longitude);
    } catch (_) {
      return null;
    }
  }

  /// Great-circle distance in metres. Keeps the geolocator plugin behind this
  /// service so widgets deal in `LatLng` only.
  static double metersBetween(LatLng a, LatLng b) => Geolocator.distanceBetween(
        a.latitude,
        a.longitude,
        b.latitude,
        b.longitude,
      );

  /// A continuous stream of the device's position for live navigation, emitting
  /// a fresh [LatLng] each time it moves at least [distanceFilterMeters]. Like
  /// [currentLocation] it stays silent — completing without emitting — rather
  /// than throwing when location is unavailable, so callers degrade gracefully.
  Stream<LatLng> positionStream({int distanceFilterMeters = 10}) async* {
    try {
      if (!await Geolocator.isLocationServiceEnabled()) return;

      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        return;
      }

      yield* Geolocator.getPositionStream(
        locationSettings: LocationSettings(
          accuracy: LocationAccuracy.high,
          distanceFilter: distanceFilterMeters,
        ),
      ).map((p) => LatLng(p.latitude, p.longitude));
    } catch (_) {
      return;
    }
  }
}
