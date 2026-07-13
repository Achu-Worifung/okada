import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../core/providers/providers.dart';
import '../data/deliveries_api.dart';
import '../data/delivery_repository_impl.dart';
import '../data/places_api.dart';
import '../domain/booking_draft.dart';
import '../domain/delivery_repository.dart';
import '../domain/entities.dart';

/// DI wiring for the booking feature.
final placesApiProvider = Provider<PlacesApi>((ref) => PlacesApi(ref.read(dioProvider)));
final deliveriesApiProvider =
    Provider<DeliveriesApi>((ref) => DeliveriesApi(ref.read(dioProvider)));

final deliveryRepositoryProvider = Provider<DeliveryRepository>(
  (ref) => DeliveryRepositoryImpl(
    places: ref.read(placesApiProvider),
    deliveries: ref.read(deliveriesApiProvider),
  ),
);

/// Holds the in-progress booking and exposes intent methods for each step.
class BookingController extends Notifier<BookingDraft> {
  DeliveryRepository get _repo => ref.read(deliveryRepositoryProvider);

  @override
  BookingDraft build() => const BookingDraft();

  void reset() => state = const BookingDraft();

  Future<void> setPickup(PlaceSuggestion suggestion) async {
    final place = await _repo.resolve(suggestion.placeId);
    state = state.copyWith(pickupPlaceId: suggestion.placeId, pickup: place);
  }

  /// Sets the drop-off currently being composed into an item (not yet added
  /// to the cart).
  Future<void> setStagingDropoff(PlaceSuggestion suggestion) async {
    final place = await _repo.resolve(suggestion.placeId);
    state = state.copyWith(stagingDropoffPlaceId: suggestion.placeId, stagingDropoff: place);
  }

  /// Sets pickup directly from coordinates (e.g. "use current location"), where
  /// there is no place_id to resolve.
  void setPickupPlace(GeoPlace place) =>
      state = state.copyWith(pickup: place);

  void setStagingDropoffPlace(GeoPlace place) =>
      state = state.copyWith(stagingDropoff: place);

  /// Adds the staged drop-off + item details as a new package in the cart.
  void addPackage({
    required PackageSize size,
    String? description,
    required String recipientName,
    required String recipientPhone,
  }) {
    state = state.addStagedPackage(
      PackageDraft(
        dropoffPlaceId: state.stagingDropoffPlaceId,
        dropoff: state.stagingDropoff!,
        packageSize: size,
        packageDescription: description,
        recipientName: recipientName,
        recipientPhone: recipientPhone,
      ),
    );
  }

  void removePackageAt(int index) => state = state.removePackageAt(index);

  void setSchedule(DateTime? scheduledAt) =>
      state = state.copyWith(scheduledAt: scheduledAt);

  void setPaymentMethod(PaymentMethod method) =>
      state = state.copyWith(paymentMethod: method);

  /// Fetches and caches the aggregate fare quote across every item's leg
  /// (pickup → each drop-off), mirroring how the backend prices the trip.
  Future<Fare> refreshQuote() async {
    final pickup = state.pickup!;
    var baseFare = 0.0, distanceKm = 0.0, distanceFee = 0.0, serviceFee = 0.0, totalFare = 0.0;
    for (final package in state.packages) {
      final leg = await _repo.quote(
        pickup.lat,
        pickup.lng,
        package.dropoff.lat,
        package.dropoff.lng,
      );
      baseFare += leg.baseFare;
      distanceKm += leg.distanceKm;
      distanceFee += leg.distanceFee;
      serviceFee += leg.serviceFee;
      totalFare += leg.totalFare;
    }
    final fare = Fare(
      baseFare: baseFare,
      distanceKm: distanceKm,
      distanceFee: distanceFee,
      serviceFee: serviceFee,
      totalFare: totalFare,
    );
    state = state.copyWith(fare: fare);
    return fare;
  }

  /// Submits the booking and returns the created delivery.
  Future<Delivery> submit() => _repo.createDelivery(state);

  Future<List<PlaceSuggestion>> search(String query) => _repo.autocomplete(query);
}

final bookingControllerProvider =
    NotifierProvider<BookingController, BookingDraft>(BookingController.new);

/// Coordinates for a route lookup. A record so the family key compares by value
/// and the same origin/destination pair reuses the cached fetch.
typedef RouteQuery = ({
  double originLat,
  double originLng,
  double destLat,
  double destLng,
});

/// The road polyline between two points, fetched from the backend (which owns
/// the directions provider). autoDispose so it's dropped when no map needs it.
final routeProvider =
    FutureProvider.autoDispose.family<List<LatLng>, RouteQuery>((ref, q) async {
  final coords = await ref
      .read(placesApiProvider)
      .route(q.originLat, q.originLng, q.destLat, q.destLng);
  return coords.map((c) => LatLng(c[0], c[1])).toList();
});
