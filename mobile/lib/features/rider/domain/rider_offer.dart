import 'package:google_maps_flutter/google_maps_flutter.dart';

/// A frame delivered over `/ws/rider` — either a new job offer or notice that
/// the sender cancelled a job this rider already holds.
sealed class RiderStreamEvent {
  const RiderStreamEvent();

  static RiderStreamEvent? fromJson(Map<String, dynamic> json) => switch (json['type']) {
        'offer' => RiderOffer.fromJson(json),
        'cancel' => RiderJobCancelled(deliveryId: json['delivery_id'] as String),
        _ => null,
      };
}

/// The sender cancelled [deliveryId] while this rider was assigned to it.
class RiderJobCancelled extends RiderStreamEvent {
  const RiderJobCancelled({required this.deliveryId});

  final String deliveryId;
}

/// A job offer pushed to a rider over `/ws/rider`.
class RiderOffer extends RiderStreamEvent {
  const RiderOffer({
    required this.deliveryId,
    required this.pickupAddress,
    required this.pickup,
    required this.dropoffAddress,
    required this.dropoff,
    required this.packageSize,
    required this.totalFare,
    required this.distanceKm,
    required this.riderDistanceKm,
    required this.expiresInS,
  });

  final String deliveryId;
  final String pickupAddress;
  final LatLng pickup;
  final String dropoffAddress;
  final LatLng dropoff;
  final String packageSize;
  final double totalFare;
  final double distanceKm;

  /// How far the rider is from the pickup point (km).
  final double riderDistanceKm;

  /// The offer window in seconds — drives the accept/decline countdown.
  final int expiresInS;

  factory RiderOffer.fromJson(Map<String, dynamic> json) {
    LatLng point(Map<String, dynamic> p) =>
        LatLng((p['lat'] as num).toDouble(), (p['lng'] as num).toDouble());
    final pickup = json['pickup'] as Map<String, dynamic>;
    final dropoff = json['dropoff'] as Map<String, dynamic>;
    return RiderOffer(
      deliveryId: json['delivery_id'] as String,
      pickupAddress: pickup['address'] as String,
      pickup: point(pickup),
      dropoffAddress: dropoff['address'] as String,
      dropoff: point(dropoff),
      packageSize: json['package_size'] as String,
      totalFare: (json['total_fare'] as num).toDouble(),
      distanceKm: (json['distance_km'] as num).toDouble(),
      riderDistanceKm: (json['rider_distance_km'] as num?)?.toDouble() ?? 0,
      expiresInS: (json['expires_in_s'] as num?)?.toInt() ?? 15,
    );
  }
}
