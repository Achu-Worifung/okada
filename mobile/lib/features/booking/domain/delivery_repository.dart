import 'entities.dart';
import 'booking_draft.dart';

/// Booking + delivery operations the UI depends on.
abstract interface class DeliveryRepository {
  Future<List<PlaceSuggestion>> autocomplete(String query);

  Future<GeoPlace> resolve(String placeId);

  Future<Fare> quote(
    double pickupLat,
    double pickupLng,
    double dropoffLat,
    double dropoffLng,
  );

  Future<Delivery> createDelivery(BookingDraft draft);

  Future<Delivery> getDelivery(String id);

  /// The sender's deliveries, newest first, for the Activity tab.
  Future<List<Delivery>> listDeliveries();

  Future<Delivery> advanceStatus(String id, DeliveryStatus next);

  /// Cancels a delivery. Only valid before the rider takes the package
  /// (server enforces the lifecycle; the UI only offers it early).
  Future<Delivery> cancelDelivery(String id);

  /// Marks one package on the trip delivered at its drop-off.
  Future<Delivery> deliverPackage(String deliveryId, String packageId);
}
