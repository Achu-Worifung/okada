import 'dart:async';
import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/providers/providers.dart';
import '../../booking/domain/entities.dart';
import '../data/rider_api.dart';
import '../domain/rider_offer.dart';

final riderApiProvider = Provider<RiderApi>((ref) => RiderApi(ref.read(dioProvider)));

/// The rider's current in-progress job, fetched once to re-hydrate
/// `RiderJobLoader` when the job screen is opened without router `extra`
/// (e.g. a cold restart). Null when nothing is in progress.
final riderActiveDeliveryProvider = FutureProvider.autoDispose<Delivery?>((ref) {
  return ref.read(riderApiProvider).getActiveJob();
});

/// The rider's completed job history and lifetime earnings.
final riderHistoryProvider = FutureProvider.autoDispose<List<Delivery>>((ref) {
  return ref.read(riderApiProvider).deliveryHistory();
});

final riderEarningsProvider = FutureProvider.autoDispose<RiderEarnings>((ref) {
  return ref.read(riderApiProvider).earnings();
});

/// The rider's withdrawal history, newest first.
final riderPayoutsProvider = FutureProvider.autoDispose<List<Payout>>((ref) {
  return ref.read(riderApiProvider).payouts();
});

/// Rider availability: online flag, last known position, and toggle state.
class RiderState {
  const RiderState({
    this.online = false,
    this.location,
    this.busy = false,
    this.error,
  });

  final bool online;
  final LatLng? location;
  final bool busy;
  final String? error;

  RiderState copyWith({
    bool? online,
    LatLng? location,
    bool? busy,
    String? error,
    bool clearError = false,
  }) =>
      RiderState(
        online: online ?? this.online,
        location: location ?? this.location,
        busy: busy ?? this.busy,
        error: clearError ? null : (error ?? this.error),
      );
}

/// Owns rider availability: flips presence on the backend and, while online,
/// pings the rider's position every few seconds (which also feeds the sender's
/// live tracking map once the rider is on a job).
class RiderController extends Notifier<RiderState> {
  Timer? _heartbeat;

  @override
  RiderState build() {
    ref.onDispose(() => _heartbeat?.cancel());
    return const RiderState();
  }

  Future<void> setOnline(bool online) async {
    if (state.busy) return;
    state = state.copyWith(busy: true, clearError: true);
    try {
      if (online) {
        final here = await ref.read(locationServiceProvider).currentLocation();
        if (here == null) {
          state = state.copyWith(
            busy: false,
            error: 'Location is needed to go online.',
          );
          return;
        }
        await ref
            .read(riderApiProvider)
            .setOnline(true, lat: here.latitude, lng: here.longitude);
        state = state.copyWith(online: true, location: here, busy: false);
        _startHeartbeat();
      } else {
        _heartbeat?.cancel();
        await ref.read(riderApiProvider).setOnline(false);
        state = state.copyWith(online: false, busy: false);
      }
    } catch (error) {
      _heartbeat?.cancel();
      state = state.copyWith(
        busy: false,
        online: false,
        error: asApiException(error).message,
      );
    }
  }

  /// Re-sync availability with the backend after a cold start. A force-killed
  /// app loses this controller's in-memory [RiderState.online] flag, but the
  /// backend may still have the rider online — their `is_online` flag (and the
  /// offer-eligibility grace window) outlives the app for a few minutes. Without
  /// this, the rider would return to a screen that says "offline" and silently
  /// receives no offers until they manually toggle off and on again.
  ///
  /// Fail-soft: any error (not a rider, offline, or offline network) leaves the
  /// state untouched, so the rider simply stays offline and can toggle manually.
  /// The backend flag is already set, so this deliberately skips re-POSTing
  /// `/riders/online` and just resumes heartbeats and the offer socket.
  Future<void> restoreOnlineIfActive() async {
    if (state.online || state.busy) return;
    try {
      if (!await ref.read(riderApiProvider).isOnline()) return;
      // A racing manual toggle may have run while we were awaiting.
      if (state.online || state.busy) return;
      final here = await ref.read(locationServiceProvider).currentLocation();
      state = state.copyWith(online: true, location: here, clearError: true);
      _startHeartbeat();
    } catch (_) {
      // Couldn't confirm — leave the rider offline; they can toggle manually.
    }
  }

  void _startHeartbeat() {
    _heartbeat?.cancel();
    _heartbeat = Timer.periodic(const Duration(seconds: 5), (_) async {
      final here = await ref.read(locationServiceProvider).currentLocation();
      if (here == null) return;
      state = state.copyWith(location: here);
      try {
        await ref.read(riderApiProvider).heartbeat(here.latitude, here.longitude);
      } catch (_) {
        // A dropped heartbeat is fine — the next tick recovers presence.
      }
    });
  }
}

final riderControllerProvider =
    NotifierProvider<RiderController, RiderState>(RiderController.new);

/// Job offers and cancellation notices streamed over `/ws/rider` while the
/// rider is online. Reconnects with a short backoff; emits nothing while
/// offline so it costs nothing then. On (re)connect, an offer already
/// outstanding for this rider is replayed by the server, so a brief drop
/// doesn't cost the rider the offer.
final riderStreamEventsProvider = StreamProvider.autoDispose<RiderStreamEvent>((ref) async* {
  final online = ref.watch(riderControllerProvider.select((s) => s.online));
  if (!online) return;

  final token = await ref.read(tokenStorageProvider).read();
  final wsClient = ref.read(wsClientProvider);
  WebSocketChannel? channel;
  ref.onDispose(() => channel?.sink.close());

  while (true) {
    try {
      channel = wsClient.trackRider(token ?? '');
      await channel.ready;
      await for (final message in channel.stream) {
        final map = jsonDecode(message as String) as Map<String, dynamic>;
        final event = RiderStreamEvent.fromJson(map);
        if (event != null) yield event;
      }
    } catch (_) {
      // Fall through to reconnect.
    }
    await channel?.sink.close();
    await Future<void>.delayed(const Duration(seconds: 2));
  }
});
