import 'entities.dart';

/// One item queued for the trip's cart, composed on the package screen before
/// being added — mirrors [Package] but pre-submission (no id/status yet).
class PackageDraft {
  const PackageDraft({
    required this.dropoffPlaceId,
    required this.dropoff,
    this.packageSize = PackageSize.small,
    this.packageDescription,
    required this.recipientName,
    required this.recipientPhone,
  });

  final String? dropoffPlaceId;
  final GeoPlace dropoff;
  final PackageSize packageSize;
  final String? packageDescription;
  final String recipientName;
  final String recipientPhone;

  Map<String, dynamic> toCreatePayload() => {
        'dropoff_address': dropoff.address,
        'dropoff_lat': dropoff.lat,
        'dropoff_lng': dropoff.lng,
        'package_size': packageSize.name,
        if (packageDescription != null) 'package_description': packageDescription,
        'recipient_name': recipientName,
        'recipient_phone': recipientPhone,
      };
}

/// Mutable-by-copy snapshot of an in-progress booking, accumulated across the
/// route → package → schedule → confirm screens before submission.
///
/// One pickup, and a cart of [packages] — each its own drop-off — so a sender
/// can load several items onto the same okada trip. [stagingDropoffPlaceId]/
/// [stagingDropoff] hold the drop-off currently being composed into a package
/// on the package screen, before it's added to the cart.
class BookingDraft {
  const BookingDraft({
    this.pickupPlaceId,
    this.pickup,
    this.stagingDropoffPlaceId,
    this.stagingDropoff,
    this.packages = const [],
    this.scheduledAt,
    this.paymentMethod = PaymentMethod.paystack,
    this.fare,
  });

  final String? pickupPlaceId;
  final GeoPlace? pickup;
  final String? stagingDropoffPlaceId;
  final GeoPlace? stagingDropoff;
  final List<PackageDraft> packages;
  final DateTime? scheduledAt;
  final PaymentMethod paymentMethod;
  final Fare? fare;

  /// Ready to move from the route screen to the package screen.
  bool get hasRoute => pickup != null && stagingDropoff != null;

  /// At least one item has been added to the cart — ready to schedule/pay.
  bool get hasPackageDetails => packages.isNotEmpty;

  BookingDraft copyWith({
    String? pickupPlaceId,
    GeoPlace? pickup,
    String? stagingDropoffPlaceId,
    GeoPlace? stagingDropoff,
    bool clearStaging = false,
    List<PackageDraft>? packages,
    DateTime? scheduledAt,
    PaymentMethod? paymentMethod,
    Fare? fare,
  }) {
    return BookingDraft(
      pickupPlaceId: pickupPlaceId ?? this.pickupPlaceId,
      pickup: pickup ?? this.pickup,
      stagingDropoffPlaceId:
          clearStaging ? null : (stagingDropoffPlaceId ?? this.stagingDropoffPlaceId),
      stagingDropoff: clearStaging ? null : (stagingDropoff ?? this.stagingDropoff),
      packages: packages ?? this.packages,
      scheduledAt: scheduledAt ?? this.scheduledAt,
      paymentMethod: paymentMethod ?? this.paymentMethod,
      fare: fare ?? this.fare,
    );
  }

  /// Adds the staged item to the cart and clears the staging slot.
  BookingDraft addStagedPackage(PackageDraft package) => copyWith(
        packages: [...packages, package],
        clearStaging: true,
      );

  BookingDraft removePackageAt(int index) =>
      copyWith(packages: [...packages]..removeAt(index));

  /// Serialises into the `POST /deliveries` request body.
  Map<String, dynamic> toCreatePayload() => {
        'pickup_address': pickup!.address,
        'pickup_lat': pickup!.lat,
        'pickup_lng': pickup!.lng,
        if (scheduledAt != null) 'scheduled_at': scheduledAt!.toUtc().toIso8601String(),
        'payment_method': paymentMethod.name,
        'packages': packages.map((p) => p.toCreatePayload()).toList(),
      };
}
