import 'entities.dart';

/// Mutable-by-copy snapshot of an in-progress booking, accumulated across the
/// route → package → schedule → confirm screens before submission.
class BookingDraft {
  const BookingDraft({
    this.pickupPlaceId,
    this.pickup,
    this.dropoffPlaceId,
    this.dropoff,
    this.packageSize = PackageSize.small,
    this.packageDescription,
    this.recipientName,
    this.recipientPhone,
    this.scheduledAt,
    this.paymentMethod = PaymentMethod.paystack,
    this.fare,
  });

  final String? pickupPlaceId;
  final GeoPlace? pickup;
  final String? dropoffPlaceId;
  final GeoPlace? dropoff;
  final PackageSize packageSize;
  final String? packageDescription;
  final String? recipientName;
  final String? recipientPhone;
  final DateTime? scheduledAt;
  final PaymentMethod paymentMethod;
  final Fare? fare;

  bool get hasRoute => pickup != null && dropoff != null;

  bool get hasPackageDetails =>
      (recipientName?.isNotEmpty ?? false) && (recipientPhone?.isNotEmpty ?? false);

  BookingDraft copyWith({
    String? pickupPlaceId,
    GeoPlace? pickup,
    String? dropoffPlaceId,
    GeoPlace? dropoff,
    PackageSize? packageSize,
    String? packageDescription,
    String? recipientName,
    String? recipientPhone,
    DateTime? scheduledAt,
    PaymentMethod? paymentMethod,
    Fare? fare,
  }) {
    return BookingDraft(
      pickupPlaceId: pickupPlaceId ?? this.pickupPlaceId,
      pickup: pickup ?? this.pickup,
      dropoffPlaceId: dropoffPlaceId ?? this.dropoffPlaceId,
      dropoff: dropoff ?? this.dropoff,
      packageSize: packageSize ?? this.packageSize,
      packageDescription: packageDescription ?? this.packageDescription,
      recipientName: recipientName ?? this.recipientName,
      recipientPhone: recipientPhone ?? this.recipientPhone,
      scheduledAt: scheduledAt ?? this.scheduledAt,
      paymentMethod: paymentMethod ?? this.paymentMethod,
      fare: fare ?? this.fare,
    );
  }

  /// Serialises into the `POST /deliveries` request body.
  Map<String, dynamic> toCreatePayload() => {
        'pickup_address': pickup!.address,
        'pickup_lat': pickup!.lat,
        'pickup_lng': pickup!.lng,
        'dropoff_address': dropoff!.address,
        'dropoff_lat': dropoff!.lat,
        'dropoff_lng': dropoff!.lng,
        'package_size': packageSize.name,
        if (packageDescription != null) 'package_description': packageDescription,
        'recipient_name': recipientName,
        'recipient_phone': recipientPhone,
        if (scheduledAt != null) 'scheduled_at': scheduledAt!.toUtc().toIso8601String(),
        'payment_method': paymentMethod.name,
      };
}
