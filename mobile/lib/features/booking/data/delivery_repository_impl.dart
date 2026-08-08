import '../domain/booking_draft.dart';
import '../domain/delivery_repository.dart';
import '../domain/entities.dart';
import 'deliveries_api.dart';
import 'places_api.dart';

/// Concrete [DeliveryRepository] composing the places + deliveries data sources.
class DeliveryRepositoryImpl implements DeliveryRepository {
  DeliveryRepositoryImpl({required PlacesApi places, required DeliveriesApi deliveries})
      : _places = places,
        _deliveries = deliveries;

  final PlacesApi _places;
  final DeliveriesApi _deliveries;

  @override
  Future<List<PlaceSuggestion>> autocomplete(
    String query, {
    double? lat,
    double? lng,
  }) => _places.autocomplete(query, lat: lat, lng: lng);

  @override
  Future<GeoPlace> resolve(String placeId) => _places.resolve(placeId);

  @override
  Future<Fare> quote(
    double pickupLat,
    double pickupLng,
    double dropoffLat,
    double dropoffLng,
  ) =>
      _deliveries.quoteByCoords(pickupLat, pickupLng, dropoffLat, dropoffLng);

  @override
  Future<Delivery> createDelivery(BookingDraft draft) =>
      _deliveries.create(draft.toCreatePayload());

  @override
  Future<Order> createOrder(BookingDraft draft) =>
      _deliveries.createOrder(draft.toOrderPayload());

  @override
  Future<Delivery> getDelivery(String id) => _deliveries.getById(id);

  @override
  Future<List<Delivery>> listDeliveries() => _deliveries.list();

  @override
  Future<Delivery> advanceStatus(String id, DeliveryStatus next) =>
      _deliveries.updateStatus(id, next.wire);

  @override
  Future<Delivery> cancelDelivery(String id) => _deliveries.cancel(id);

  @override
  Future<Delivery> rateDelivery(String id, int rating, {String? note}) =>
      _deliveries.rate(id, rating, note: note);
}
