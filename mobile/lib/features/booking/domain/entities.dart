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

class Delivery {
  const Delivery({
    required this.id,
    required this.status,
    required this.pickupAddress,
    required this.pickupLat,
    required this.pickupLng,
    required this.dropoffAddress,
    required this.dropoffLat,
    required this.dropoffLng,
    required this.recipientName,
    required this.fare,
    required this.paymentMethod,
    required this.paymentStatus,
    this.riderId,
    this.scheduledAt,
    this.rating,
    this.ratingNote,
    this.createdAt,
    this.events = const [],
  });

  final String id;
  final DeliveryStatus status;
  final String pickupAddress;
  final double pickupLat;
  final double pickupLng;
  final String dropoffAddress;
  final double dropoffLat;
  final double dropoffLng;
  final String recipientName;
  final Fare fare;
  final PaymentMethod paymentMethod;
  final String paymentStatus;
  final String? riderId;

  /// When set and still in the future, this delivery hasn't been dispatched
  /// yet — it's booked for later, not actively searching for a rider.
  final DateTime? scheduledAt;

  /// The sender's post-delivery star rating of the rider (1-5), if given.
  final int? rating;
  final String? ratingNote;
  final DateTime? createdAt;
  final List<DeliveryEvent> events;

  factory Delivery.fromJson(Map<String, dynamic> json) => Delivery(
        id: json['id'] as String,
        status: DeliveryStatus.fromString(json['status'] as String),
        pickupAddress: json['pickup_address'] as String,
        pickupLat: (json['pickup_lat'] as num).toDouble(),
        pickupLng: (json['pickup_lng'] as num).toDouble(),
        dropoffAddress: json['dropoff_address'] as String,
        dropoffLat: (json['dropoff_lat'] as num).toDouble(),
        dropoffLng: (json['dropoff_lng'] as num).toDouble(),
        recipientName: json['recipient_name'] as String,
        fare: Fare.fromJson(json),
        paymentMethod:
            json['payment_method'] == 'cash' ? PaymentMethod.cash : PaymentMethod.paystack,
        paymentStatus: json['payment_status'] as String,
        riderId: json['rider_id'] as String?,
        scheduledAt: json['scheduled_at'] != null
            ? DateTime.tryParse(json['scheduled_at'] as String)
            : null,
        rating: (json['rating'] as num?)?.toInt(),
        ratingNote: json['rating_note'] as String?,
        createdAt: json['created_at'] != null
            ? DateTime.tryParse(json['created_at'] as String)
            : null,
        events: (json['events'] as List? ?? [])
            .map((e) => DeliveryEvent.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}
