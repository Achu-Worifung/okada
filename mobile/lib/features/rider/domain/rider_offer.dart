import 'package:google_maps_flutter/google_maps_flutter.dart';

/// One stop on an offered trip — a package's drop-off.
class OfferStop {
  const OfferStop({required this.address, required this.point, required this.packageSize});

  final String address;
  final LatLng point;
  final String packageSize;

  factory OfferStop.fromJson(Map<String, dynamic> json) => OfferStop(
        address: json['address'] as String,
        point: LatLng((json['lat'] as num).toDouble(), (json['lng'] as num).toDouble()),
        packageSize: json['package_size'] as String,
      );
}

/// A job offer pushed to a rider over `/ws/rider`. A trip can carry several
/// packages — [stops] holds one entry per drop-off, in stop order.
class RiderOffer {
  const RiderOffer({
    required this.deliveryId,
    required this.pickupAddress,
    required this.pickup,
    required this.stops,
    required this.totalFare,
    required this.distanceKm,
    required this.riderDistanceKm,
    required this.expiresInS,
  });

  final String deliveryId;
  final String pickupAddress;
  final LatLng pickup;
  final List<OfferStop> stops;
  final double totalFare;
  final double distanceKm;

  /// How far the rider is from the pickup point (km).
  final double riderDistanceKm;

  /// The offer window in seconds — drives the accept/decline countdown.
  final int expiresInS;

  bool get isMultiStop => stops.length > 1;

  factory RiderOffer.fromJson(Map<String, dynamic> json) {
    LatLng point(Map<String, dynamic> p) =>
        LatLng((p['lat'] as num).toDouble(), (p['lng'] as num).toDouble());
    final pickup = json['pickup'] as Map<String, dynamic>;
    return RiderOffer(
      deliveryId: json['delivery_id'] as String,
      pickupAddress: pickup['address'] as String,
      pickup: point(pickup),
      stops: (json['stops'] as List? ?? [])
          .map((s) => OfferStop.fromJson(s as Map<String, dynamic>))
          .toList(),
      totalFare: (json['total_fare'] as num).toDouble(),
      distanceKm: (json['distance_km'] as num).toDouble(),
      riderDistanceKm: (json['rider_distance_km'] as num?)?.toDouble() ?? 0,
      expiresInS: (json['expires_in_s'] as num?)?.toInt() ?? 15,
    );
  }
}
