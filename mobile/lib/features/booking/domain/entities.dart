// Domain entities for the booking + delivery flow. Pure Dart, no framework or
// serialization concerns leak into the UI through these types.

class PlaceSuggestion {
  const PlaceSuggestion({required this.placeId, required this.title, required this.subtitle});

  final String placeId;
  final String title;
  final String subtitle;

  factory PlaceSuggestion.fromJson(Map<String, dynamic> json) => PlaceSuggestion(
        placeId: json['place_id'] as String,
        title: json['title'] as String,
        subtitle: json['subtitle'] as String,
      );
}

/// A place resolved to coordinates — what a delivery route is built from.
class GeoPlace {
  const GeoPlace({required this.address, required this.lat, required this.lng});

  final String address;
  final double lat;
  final double lng;

  factory GeoPlace.fromJson(Map<String, dynamic> json) => GeoPlace(
        address: json['address'] as String,
        lat: (json['lat'] as num).toDouble(),
        lng: (json['lng'] as num).toDouble(),
      );
}

enum PackageSize {
  small,
  medium,
  large;

  String get label => switch (this) {
        PackageSize.small => 'Small',
        PackageSize.medium => 'Medium',
        PackageSize.large => 'Large',
      };

  String get hint => switch (this) {
        PackageSize.small => 'Documents',
        PackageSize.medium => 'Shoebox',
        PackageSize.large => 'Big bag',
      };
}

enum PaymentMethod {
  cash,
  paystack;

  String get label => this == PaymentMethod.cash ? 'Cash' : 'Paystack';
}

class Fare {
  const Fare({
    required this.baseFare,
    required this.distanceKm,
    required this.distanceFee,
    required this.serviceFee,
    required this.totalFare,
  });

  final double baseFare;
  final double distanceKm;
  final double distanceFee;
  final double serviceFee;
  final double totalFare;

  factory Fare.fromJson(Map<String, dynamic> json) => Fare(
        baseFare: (json['base_fare'] as num).toDouble(),
        distanceKm: (json['distance_km'] as num).toDouble(),
        distanceFee: (json['distance_fee'] as num).toDouble(),
        serviceFee: (json['service_fee'] as num).toDouble(),
        totalFare: (json['total_fare'] as num).toDouble(),
      );
}

enum DeliveryStatus {
  pending,
  accepted,
  pickedUp,
  inTransit,
  delivered,
  cancelled,
  expired;

  /// The wire value the backend uses for this status.
  String get wire => switch (this) {
        DeliveryStatus.pending => 'pending',
        DeliveryStatus.accepted => 'accepted',
        DeliveryStatus.pickedUp => 'picked_up',
        DeliveryStatus.inTransit => 'in_transit',
        DeliveryStatus.delivered => 'delivered',
        DeliveryStatus.cancelled => 'cancelled',
        DeliveryStatus.expired => 'expired',
      };

  static DeliveryStatus fromString(String value) => switch (value) {
        'pending' => DeliveryStatus.pending,
        'accepted' => DeliveryStatus.accepted,
        'picked_up' => DeliveryStatus.pickedUp,
        'in_transit' => DeliveryStatus.inTransit,
        'delivered' => DeliveryStatus.delivered,
        'cancelled' => DeliveryStatus.cancelled,
        'expired' => DeliveryStatus.expired,
        _ => DeliveryStatus.pending,
      };
}

class DeliveryEvent {
  const DeliveryEvent({required this.status, this.note, this.createdAt});

  final DeliveryStatus status;
  final String? note;
  final DateTime? createdAt;

  factory DeliveryEvent.fromJson(Map<String, dynamic> json) => DeliveryEvent(
        status: DeliveryStatus.fromString(json['status'] as String),
        note: json['note'] as String?,
        createdAt: json['created_at'] != null
            ? DateTime.tryParse(json['created_at'] as String)
            : null,
      );
}

/// Lifecycle of one item within a multi-package trip — tracked independently
/// so a sender always knows exactly where *their* item is, Amazon-style.
enum PackageStatus {
  pending,
  inTransit,
  delivered;

  String get wire => switch (this) {
        PackageStatus.pending => 'pending',
        PackageStatus.inTransit => 'in_transit',
        PackageStatus.delivered => 'delivered',
      };

  static PackageStatus fromString(String value) => switch (value) {
        'in_transit' => PackageStatus.inTransit,
        'delivered' => PackageStatus.delivered,
        _ => PackageStatus.pending,
      };
}

/// One item on a delivery trip — its own drop-off, recipient and progress.
class Package {
  const Package({
    required this.id,
    required this.sequence,
    required this.trackingCode,
    required this.dropoffAddress,
    required this.dropoffLat,
    required this.dropoffLng,
    required this.packageSize,
    this.packageDescription,
    required this.recipientName,
    required this.recipientPhone,
    required this.fare,
    required this.status,
    this.stopsAway,
    this.deliveredAt,
  });

  final String id;
  final int sequence;
  final String trackingCode;
  final String dropoffAddress;
  final double dropoffLat;
  final double dropoffLng;
  final PackageSize packageSize;
  final String? packageDescription;
  final String recipientName;
  final String recipientPhone;
  final double fare;
  final PackageStatus status;

  /// Stops remaining before the rider reaches this package's drop-off.
  /// 0 = next stop. null = the trip hasn't picked up yet.
  final int? stopsAway;
  final DateTime? deliveredAt;

  Package copyWith({PackageStatus? status, int? stopsAway, DateTime? deliveredAt}) => Package(
        id: id,
        sequence: sequence,
        trackingCode: trackingCode,
        dropoffAddress: dropoffAddress,
        dropoffLat: dropoffLat,
        dropoffLng: dropoffLng,
        packageSize: packageSize,
        packageDescription: packageDescription,
        recipientName: recipientName,
        recipientPhone: recipientPhone,
        fare: fare,
        status: status ?? this.status,
        stopsAway: stopsAway ?? this.stopsAway,
        deliveredAt: deliveredAt ?? this.deliveredAt,
      );

  /// "1 stop away", "Next stop", "Delivered" — the Amazon-style one-liner.
  String get progressLabel {
    if (status == PackageStatus.delivered) return 'Delivered';
    final away = stopsAway;
    if (away == null) return 'Preparing for pickup';
    if (away == 0) return 'Next stop';
    return '$away ${away == 1 ? 'stop' : 'stops'} away';
  }

  factory Package.fromJson(Map<String, dynamic> json) => Package(
        id: json['id'] as String,
        sequence: json['sequence'] as int,
        trackingCode: json['tracking_code'] as String,
        dropoffAddress: json['dropoff_address'] as String,
        dropoffLat: (json['dropoff_lat'] as num).toDouble(),
        dropoffLng: (json['dropoff_lng'] as num).toDouble(),
        packageSize: PackageSize.values.byName(json['package_size'] as String),
        packageDescription: json['package_description'] as String?,
        recipientName: json['recipient_name'] as String,
        recipientPhone: json['recipient_phone'] as String,
        fare: (json['fare'] as num).toDouble(),
        status: PackageStatus.fromString(json['status'] as String),
        stopsAway: json['stops_away'] as int?,
        deliveredAt: json['delivered_at'] != null
            ? DateTime.tryParse(json['delivered_at'] as String)
            : null,
      );
}

class Delivery {
  const Delivery({
    required this.id,
    required this.status,
    required this.pickupAddress,
    required this.pickupLat,
    required this.pickupLng,
    required this.fare,
    required this.paymentMethod,
    required this.paymentStatus,
    this.createdAt,
    this.packages = const [],
    this.events = const [],
  });

  final String id;
  final DeliveryStatus status;
  final String pickupAddress;
  final double pickupLat;
  final double pickupLng;
  final Fare fare;
  final PaymentMethod paymentMethod;
  final String paymentStatus;
  final DateTime? createdAt;
  final List<Package> packages;
  final List<DeliveryEvent> events;

  /// True once this trip carries more than one item.
  bool get isMultiPackage => packages.length > 1;

  /// The package still awaiting hand-off that's furthest along (next up),
  /// falling back to the first package before the trip has picked up.
  Package? get nextPackage {
    final pending = packages.where((p) => p.status != PackageStatus.delivered);
    if (pending.isEmpty) return packages.isEmpty ? null : packages.first;
    return pending.reduce((a, b) => (a.stopsAway ?? 0) <= (b.stopsAway ?? 0) ? a : b);
  }

  factory Delivery.fromJson(Map<String, dynamic> json) => Delivery(
        id: json['id'] as String,
        status: DeliveryStatus.fromString(json['status'] as String),
        pickupAddress: json['pickup_address'] as String,
        pickupLat: (json['pickup_lat'] as num).toDouble(),
        pickupLng: (json['pickup_lng'] as num).toDouble(),
        fare: Fare.fromJson(json),
        paymentMethod:
            json['payment_method'] == 'cash' ? PaymentMethod.cash : PaymentMethod.paystack,
        paymentStatus: json['payment_status'] as String,
        createdAt: json['created_at'] != null
            ? DateTime.tryParse(json['created_at'] as String)
            : null,
        packages: (json['packages'] as List? ?? [])
            .map((e) => Package.fromJson(e as Map<String, dynamic>))
            .toList(),
        events: (json['events'] as List? ?? [])
            .map((e) => DeliveryEvent.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}
