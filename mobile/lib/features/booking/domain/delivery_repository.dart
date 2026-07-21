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

  /// Books a multi-drop order — one delivery when the drops share a direction,
  /// several (one rider each) when they diverge.
  Future<Order> createOrder(BookingDraft draft);

  Future<Delivery> getDelivery(String id);

  /// The sender's deliveries, newest first, for the Activity tab.
  Future<List<Delivery>> listDeliveries();

  Future<Delivery> advanceStatus(String id, DeliveryStatus next);

  /// Cancels a delivery. Only valid before the rider takes the package
  /// (server enforces the lifecycle; the UI only offers it early).
  Future<Delivery> cancelDelivery(String id);

  /// Rates the rider once a delivery is delivered (server allows once each).
  Future<Delivery> rateDelivery(String id, int rating, {String? note});
}
