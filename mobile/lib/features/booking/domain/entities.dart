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

/// How the sender wants the handover confirmed. Wire values (the enum names)
/// match the backend: none / otp / photo.
enum DeliveryVerification {
  none,
  otp,
  photo;

  static DeliveryVerification fromWire(String? value) => switch (value) {
        'otp' => DeliveryVerification.otp,
        'photo' => DeliveryVerification.photo,
        _ => DeliveryVerification.none,
      };

  /// "OTP" is jargon that assumes prior knowledge; the thing itself is a PIN,
  /// which is what people already call it and what the SMS says too.
  String get label => switch (this) {
        DeliveryVerification.none => 'No confirmation',
        DeliveryVerification.otp => 'PIN code',
        DeliveryVerification.photo => 'Photo proof',
      };

  String get hint => switch (this) {
        DeliveryVerification.none => 'The rider just marks it delivered',
        DeliveryVerification.otp => 'We text your recipient a PIN. The rider '
            'has to enter it to finish the delivery.',
        DeliveryVerification.photo =>
          'The rider photographs the package at the door, and you see the photo',
      };

  /// What the sender should expect to happen at handover — shown while the
  /// delivery is in flight, because the choice was made screens ago and the
  /// moment it matters is when the rider is at the door. Empty when there is
  /// nothing to expect.
  String get handoverNote => switch (this) {
        DeliveryVerification.none => '',
        DeliveryVerification.otp =>
          'At drop-off, your recipient gives the rider the PIN we texted them.',
        DeliveryVerification.photo =>
          "At drop-off, the rider takes a photo. You'll see it here.",
      };

  /// Whether a handover confirmation was asked for at all.
  bool get isRequired => this != DeliveryVerification.none;
}

class Fare {
  const Fare({
    required this.baseFare,
    required this.distanceKm,
    required this.distanceFee,
    required this.serviceFee,
    required this.totalFare,
    this.quoteToken,
  });

  final double baseFare;
  final double distanceKm;
  final double distanceFee;
  final double serviceFee;
  final double totalFare;

  /// The signed lock for this quote. Sent back at booking so the customer is
  /// charged exactly this fare, even if the rate card changes in between. Null
  /// when this fare came from somewhere other than a quote endpoint.
  final String? quoteToken;

  factory Fare.fromJson(Map<String, dynamic> json) => Fare(
        baseFare: (json['base_fare'] as num).toDouble(),
        distanceKm: (json['distance_km'] as num).toDouble(),
        distanceFee: (json['distance_fee'] as num).toDouble(),
        serviceFee: (json['service_fee'] as num).toDouble(),
        totalFare: (json['total_fare'] as num).toDouble(),
        quoteToken: json['quote_token'] as String?,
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

/// The happy path through a delivery, in order — what the tracking timeline
/// draws. Cancelled and expired are exits from the sequence, not points on it,
/// so they aren't here; the tracking sheet hides the timeline for terminal
/// states rather than trying to place them.
const deliveryTimelineSteps = [
  DeliveryStatus.pending,
  DeliveryStatus.accepted,
  DeliveryStatus.pickedUp,
  DeliveryStatus.inTransit,
  DeliveryStatus.delivered,
];

/// A chosen extra drop-off while booking a multi-drop order: where it goes, who
/// receives it, and what's in it. The primary drop stays on the [BookingDraft]'s
/// dropoff/recipient/package fields; these are the additional ones.
class DropDraft {
  const DropDraft({
    required this.place,
    required this.recipientName,
    required this.recipientPhone,
    this.packageSize = PackageSize.small,
    this.description,
  });

  final GeoPlace place;
  final String recipientName;
  final String recipientPhone;
  final PackageSize packageSize;
  final String? description;

  Map<String, dynamic> toJson() => {
        'dropoff_address': place.address,
        'dropoff_lat': place.lat,
        'dropoff_lng': place.lng,
        'recipient_name': recipientName,
        'recipient_phone': recipientPhone,
        'package_size': packageSize.name,
        if (description != null) 'package_description': description,
      };
}

/// Lifecycle of one drop within a multi-stop trip. Tracked per stop because a
/// single okada carries several packages: "out for delivery" means something
/// different for each recipient, and only one of them is actually being ridden
/// to at any moment.
enum StopStatus {
  pending,
  inTransit,
  delivered;

  static StopStatus fromString(String value) => switch (value) {
        'in_transit' => StopStatus.inTransit,
        'delivered' => StopStatus.delivered,
        _ => StopStatus.pending,
      };
}

/// A single drop-off within a multi-stop delivery (read model).
class DeliveryStop {
  const DeliveryStop({
    required this.id,
    required this.sequence,
    required this.dropoffAddress,
    required this.dropoffLat,
    required this.dropoffLng,
    required this.recipientName,
    required this.status,
    this.recipientPhone = '',
    this.proofUploaded = false,
  });

  final String id;
  final int sequence;
  final String dropoffAddress;
  final double dropoffLat;
  final double dropoffLng;
  final String recipientName;
  final String recipientPhone;
  final StopStatus status;

  /// Whether this stop's proof photo is uploaded (photo verification).
  final bool proofUploaded;

  bool get isDelivered => status == StopStatus.delivered;

  /// This is the drop the rider is riding to right now — the one whose sender
  /// should see "on the way" rather than "waiting".
  bool get isInTransit => status == StopStatus.inTransit;

  factory DeliveryStop.fromJson(Map<String, dynamic> json) => DeliveryStop(
        id: json['id'] as String,
        sequence: json['sequence'] as int,
        dropoffAddress: json['dropoff_address'] as String,
        dropoffLat: (json['dropoff_lat'] as num).toDouble(),
        dropoffLng: (json['dropoff_lng'] as num).toDouble(),
        recipientName: json['recipient_name'] as String,
        recipientPhone: json['recipient_phone'] as String? ?? '',
        status: StopStatus.fromString(json['status'] as String),
        proofUploaded: json['proof_uploaded'] as bool? ?? false,
      );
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
    required this.recipientPhone,
    required this.fare,
    required this.paymentMethod,
    required this.paymentStatus,
    this.verificationMethod = DeliveryVerification.none,
    this.proofUploaded = false,
    this.riderId,
    this.scheduledAt,
    this.rating,
    this.ratingNote,
    this.orderGroupId,
    this.createdAt,
    this.disputableUntil,
    this.events = const [],
    this.stops = const [],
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
  final String recipientPhone;
  final Fare fare;
  final PaymentMethod paymentMethod;
  final String paymentStatus;

  /// How this delivery's handover is confirmed, and whether the rider has
  /// uploaded a proof photo (only meaningful when [verificationMethod] is photo).
  final DeliveryVerification verificationMethod;
  final bool proofUploaded;
  final String? riderId;

  /// When set and still in the future, this delivery hasn't been dispatched
  /// yet — it's booked for later, not actively searching for a rider.
  final DateTime? scheduledAt;

  /// The sender's post-delivery star rating of the rider (1-5), if given.
  final int? rating;
  final String? ratingNote;

  /// Set when this delivery is one of several split from a single multi-drop
  /// booking (drops that diverged in direction); null for a standalone one.
  final String? orderGroupId;
  final DateTime? createdAt;

  /// The deadline for reporting a problem with this delivery. Null means there
  /// is none — it hasn't been delivered, the window is switched off, or it
  /// predates the server recording completion times.
  ///
  /// Reporting freezes the rider's fare, which is why it can't stay open
  /// forever, and why the app checks this rather than letting a sender write
  /// out a report the server will refuse.
  final DateTime? disputableUntil;

  final List<DeliveryEvent> events;

  /// Earlier drop-offs (waypoints); empty for a single-drop delivery. The final
  /// destination is the dropoff/recipient fields above.
  final List<DeliveryStop> stops;

  /// A delivery carrying more than one package (final destination + waypoints).
  bool get isMultiDrop => stops.isNotEmpty;

  /// A future-dated delivery still waiting for its scheduled dispatch time.
  bool get isUpcoming =>
      status == DeliveryStatus.pending &&
      scheduledAt != null &&
      scheduledAt!.isAfter(DateTime.now());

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
        recipientPhone: json['recipient_phone'] as String? ?? '',
        fare: Fare.fromJson(json),
        paymentMethod:
            json['payment_method'] == 'cash' ? PaymentMethod.cash : PaymentMethod.paystack,
        paymentStatus: json['payment_status'] as String,
        verificationMethod:
            DeliveryVerification.fromWire(json['verification_method'] as String?),
        proofUploaded: json['proof_uploaded'] as bool? ?? false,
        riderId: json['rider_id'] as String?,
        scheduledAt: json['scheduled_at'] != null
            ? DateTime.tryParse(json['scheduled_at'] as String)
            : null,
        rating: (json['rating'] as num?)?.toInt(),
        ratingNote: json['rating_note'] as String?,
        orderGroupId: json['order_group_id'] as String?,
        createdAt: json['created_at'] != null
            ? DateTime.tryParse(json['created_at'] as String)
            : null,
        disputableUntil: json['disputable_until'] != null
            ? DateTime.tryParse(json['disputable_until'] as String)
            : null,
        events: (json['events'] as List? ?? [])
            .map((e) => DeliveryEvent.fromJson(e as Map<String, dynamic>))
            .toList(),
        stops: (json['stops'] as List? ?? [])
            .map((e) => DeliveryStop.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

/// The result of booking a multi-drop order: one delivery when the drops share a
/// direction, or several (one rider each) when they diverge.
class Order {
  const Order({
    required this.orderGroupId,
    required this.split,
    required this.deliveries,
  });

  final String? orderGroupId;
  final bool split;
  final List<Delivery> deliveries;

  factory Order.fromJson(Map<String, dynamic> json) => Order(
        orderGroupId: json['order_group_id'] as String?,
        split: json['split'] as bool,
        deliveries: (json['deliveries'] as List? ?? [])
            .map((e) => Delivery.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}
