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
    this.paymentMethodId,
    this.verificationMethod = DeliveryVerification.none,
    this.additionalDrops = const [],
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

  /// A saved Mobile Money account to debit directly; null = Paystack checkout.
  final String? paymentMethodId;

  /// How the recipient's handover is confirmed (chosen at booking).
  final DeliveryVerification verificationMethod;

  /// Extra drop-offs beyond the primary one (dropoff/recipient above). Empty for
  /// an ordinary single-drop booking.
  final List<DropDraft> additionalDrops;
  final Fare? fare;

  bool get hasRoute => pickup != null && dropoff != null;

  bool get isMultiDrop => additionalDrops.isNotEmpty;

  /// All drop points (`[lat, lng]`), primary first — for the split estimate.
  List<List<double>> get allDropPoints => [
        if (dropoff != null) [dropoff!.lat, dropoff!.lng],
        for (final d in additionalDrops) [d.place.lat, d.place.lng],
      ];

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
    String? paymentMethodId,
    bool clearPaymentMethodId = false,
    DeliveryVerification? verificationMethod,
    List<DropDraft>? additionalDrops,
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
      paymentMethodId:
          clearPaymentMethodId ? null : (paymentMethodId ?? this.paymentMethodId),
      verificationMethod: verificationMethod ?? this.verificationMethod,
      additionalDrops: additionalDrops ?? this.additionalDrops,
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
        'verification_method': verificationMethod.name,
        if (scheduledAt != null) 'scheduled_at': scheduledAt!.toUtc().toIso8601String(),
        'payment_method': paymentMethod.name,
        if (paymentMethodId != null) 'payment_method_id': paymentMethodId,
        // Lock the fare the customer was shown: booking with this token charges
        // exactly the quoted price even if the rate card moved since.
        if (fare?.quoteToken != null) 'quote_token': fare!.quoteToken,
      };

  /// Serialises into the `POST /deliveries/order` body — the single-drop payload
  /// plus any additional drop-offs, which the backend may split across riders.
  ///
  /// The quote token is dropped here: it locks a single pickup→dropoff fare, but
  /// a split order re-prices each divided leg on its own, so a one-leg lock does
  /// not apply.
  Map<String, dynamic> toOrderPayload() {
    final payload = toCreatePayload()..remove('quote_token');
    return {
      ...payload,
      'additional_stops': [for (final d in additionalDrops) d.toJson()],
    };
  }
}
