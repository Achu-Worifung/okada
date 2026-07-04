import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
import '../../../shared/widgets/soma_map.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/booking_controller.dart';
import '../data/nearby_riders_api.dart';

/// Recent/suggested destinations shown on the home sheet.
final recentPlacesProvider = FutureProvider.autoDispose<List<PlaceSuggestion>>((ref) {
  return ref.read(deliveryRepositoryProvider).autocomplete('');
});

final _nearbyRidersApiProvider = Provider<NearbyRidersApi>(
  (ref) => NearbyRidersApi(ref.read(dioProvider)),
);

/// Ambient "okada near you" layer for the home map. Polls `/riders/nearby`
/// around the device location every few seconds; a failed poll keeps the last
/// good result rather than clearing the map. Auto-disposes when home is left.
final nearbyRidersProvider =
    StreamProvider.autoDispose<List<NearbyRider>>((ref) async* {
  final api = ref.read(_nearbyRidersApiProvider);
  final here =
      await ref.read(locationServiceProvider).currentLocation() ?? SomaMap.accra;

  var last = <NearbyRider>[];
  while (true) {
    try {
      last = await api.nearby(here.latitude, here.longitude);
    } catch (_) {
      // Keep the previous set on a transient failure.
    }
    yield last;
    await Future<void>.delayed(const Duration(seconds: 6));
  }
});
