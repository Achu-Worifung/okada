import 'package:flutter_riverpod/flutter_riverpod.dart';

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

  Future<void> setDropoff(PlaceSuggestion suggestion) async {
    final place = await _repo.resolve(suggestion.placeId);
    state = state.copyWith(dropoffPlaceId: suggestion.placeId, dropoff: place);
  }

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

  void setSchedule(DateTime? scheduledAt) =>
      state = state.copyWith(scheduledAt: scheduledAt);

  void setPaymentMethod(PaymentMethod method) =>
      state = state.copyWith(paymentMethod: method);

  /// Fetches and caches the fare quote for the chosen route.
  Future<Fare> refreshQuote() async {
    final fare = await _repo.quote(state.pickupPlaceId!, state.dropoffPlaceId!);
    state = state.copyWith(fare: fare);
    return fare;
  }

  /// Submits the booking and returns the created delivery.
  Future<Delivery> submit() => _repo.createDelivery(state);

  Future<List<PlaceSuggestion>> search(String query) => _repo.autocomplete(query);
}

final bookingControllerProvider =
    NotifierProvider<BookingController, BookingDraft>(BookingController.new);
