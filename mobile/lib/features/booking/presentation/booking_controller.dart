import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../core/providers/providers.dart';
import '../../../core/storage/recent_recipients_storage.dart';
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

/// Where the sender is, for ranking place suggestions near them.
///
/// Read once and cached for the session rather than per keystroke: a GPS fix
/// costs seconds and search only needs to know which town you're in. Null when
/// location is unavailable, which costs relevance and nothing else.
final searchOriginProvider = FutureProvider<LatLng?>(
  (ref) => ref.read(locationServiceProvider).currentLocation(),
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

  Future<void> setDropoff(PlaceSuggestion suggestion) async {
    final place = await _repo.resolve(suggestion.placeId);
    state = state.copyWith(dropoffPlaceId: suggestion.placeId, dropoff: place);
  }

  /// Sets pickup directly from coordinates (e.g. "use current location"), where
  /// there is no place_id to resolve.
  void setPickupPlace(GeoPlace place) =>
      state = state.copyWith(pickup: place);

  void setDropoffPlace(GeoPlace place) =>
      state = state.copyWith(dropoff: place);

  void setPackage({
    required PackageSize size,
    String? description,
    required String recipientName,
    required String recipientPhone,
  }) {
    state = state.copyWith(
      packageSize: size,
      packageDescription: description,
      recipientName: recipientName,
      recipientPhone: recipientPhone,
    );
  }

  /// Adds an extra drop-off to the order (a second recipient/location).
  void addDrop(DropDraft drop) =>
      state = state.copyWith(additionalDrops: [...state.additionalDrops, drop]);

  /// Removes the additional drop-off at [index] (0-based over additionalDrops).
  void removeDrop(int index) {
    final next = [...state.additionalDrops]..removeAt(index);
    state = state.copyWith(additionalDrops: next);
  }

  void setVerificationMethod(DeliveryVerification method) =>
      state = state.copyWith(verificationMethod: method);

  void setSchedule(DateTime? scheduledAt) =>
      state = state.copyWith(scheduledAt: scheduledAt);

  void setPaymentMethod(PaymentMethod method) =>
      state = state.copyWith(paymentMethod: method);

  /// Pick a saved MoMo account to debit, or null for the Paystack checkout.
  void setPaymentMethodId(String? id) => state = id == null
      ? state.copyWith(clearPaymentMethodId: true)
      : state.copyWith(paymentMethodId: id);

  /// Fetches and caches the fare quote for the chosen route, by coordinates so
  /// it works for "current location" pickups that have no place_id.
  Future<Fare> refreshQuote() async {
    final fare = await _repo.quote(
      state.pickup!.lat,
      state.pickup!.lng,
      state.dropoff!.lat,
      state.dropoff!.lng,
    );
    state = state.copyWith(fare: fare);
    return fare;
  }

  /// Submits the booking and returns the created delivery.
  Future<Delivery> submit() async {
    final delivery = await _repo.createDelivery(state);
    _rememberRecipients();
    return delivery;
  }

  /// Submits a multi-drop order, which the backend may split across riders.
  Future<Order> submitOrder() async {
    final order = await _repo.createOrder(state);
    _rememberRecipients();
    return order;
  }

  /// Feeds this booking's recipients into the quick-fill suggestions for the
  /// next one. Best-effort — a storage hiccup must not fail the booking.
  void _rememberRecipients() {
    final draft = state;
    ref
        .read(recentRecipientsStorageProvider)
        .remember([
          if (draft.recipientName != null && draft.recipientPhone != null)
            RecentRecipient(
              name: draft.recipientName!,
              phone: draft.recipientPhone!,
            ),
          for (final d in draft.additionalDrops)
            RecentRecipient(name: d.recipientName, phone: d.recipientPhone),
        ])
        .catchError((_) {});
  }

  Future<List<PlaceSuggestion>> search(String query) async {
    // Best-effort: a location we can't get just means unranked results, so it
    // must never fail the search.
    LatLng? here;
    try {
      here = await ref.read(searchOriginProvider.future);
    } catch (_) {
      here = null;
    }
    return _repo.autocomplete(
      query,
      lat: here?.latitude,
      lng: here?.longitude,
    );
  }
}

final bookingControllerProvider =
    NotifierProvider<BookingController, BookingDraft>(BookingController.new);

/// The rider's proof-of-delivery photo bytes, for photo-verified deliveries.
/// autoDispose so the image is dropped when the tracking screen goes away.
final deliveryProofProvider =
    FutureProvider.autoDispose.family<Uint8List, String>(
  (ref, id) => ref.read(deliveriesApiProvider).proofPhoto(id),
);

/// A waypoint's proof photo bytes, keyed by (deliveryId, stopId).
typedef StopRef = ({String deliveryId, String stopId});

final deliveryStopProofProvider =
    FutureProvider.autoDispose.family<Uint8List, StopRef>(
  (ref, ref_) =>
      ref.read(deliveriesApiProvider).stopProofPhoto(ref_.deliveryId, ref_.stopId),
);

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
