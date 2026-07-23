import 'dart:async';
import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../../../core/providers/providers.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/booking_controller.dart';

/// One-shot fetch of the delivery's static details (route, fare, recipient).
final deliveryDetailProvider =
    FutureProvider.autoDispose.family<Delivery, String>((ref, id) {
  return ref.read(deliveryRepositoryProvider).getDelivery(id);
});

/// Health of the live-tracking WebSocket, surfaced so the UI can reassure the
/// user instead of silently showing a frozen status when the network drops.
enum TrackingConnection { connecting, live, reconnecting, offline }

/// A snapshot of the live tracking channel: the latest known [status], the
/// rider's last live [riderPosition] (real GPS, null until the first location
/// frame), plus the [connection] health. [status] is null only before the very
/// first message, where the caller falls back to the delivery's fetched status.
class TrackingState {
  const TrackingState({
    this.status,
    this.riderPosition,
    required this.connection,
    this.deliveredStopIds = const {},
  });

  final DeliveryStatus? status;
  final LatLng? riderPosition;
  final TrackingConnection connection;

  /// Ids of waypoints reported delivered live over the channel (multi-drop).
  /// Merged with each stop's fetched status so progress shows without a refetch.
  final Set<String> deliveredStopIds;

  @override
  bool operator ==(Object other) =>
      other is TrackingState &&
      other.status == status &&
      other.riderPosition == riderPosition &&
      other.connection == connection &&
      other.deliveredStopIds.length == deliveredStopIds.length &&
      other.deliveredStopIds.containsAll(deliveredStopIds);

  @override
  int get hashCode =>
      Object.hash(status, riderPosition, connection, deliveredStopIds.length);
}

/// Live status stream over the tracking WebSocket, hardened for spotty mobile
/// data: it replays history on connect, then reconnects automatically with a
/// capped exponential backoff, emitting the connection health at every step so
/// the user is never left guessing whether tracking is live or stalled. Stops
/// reconnecting once the delivery reaches a terminal state.
final trackingStatusProvider = StreamProvider.autoDispose
    .family<TrackingState, String>((ref, id) async* {
  final token = await ref.read(tokenStorageProvider).read();
  final wsClient = ref.read(wsClientProvider);

  WebSocketChannel? channel;
  ref.onDispose(() => channel?.sink.close());

  var attempt = 0;
  DeliveryStatus? lastStatus;
  LatLng? lastPosition;
  final deliveredStops = <String>{};

  while (true) {
    yield TrackingState(
      status: lastStatus,
      riderPosition: lastPosition,
      connection: attempt == 0
          ? TrackingConnection.connecting
          : TrackingConnection.reconnecting,
      deliveredStopIds: {...deliveredStops},
    );

    try {
      channel = wsClient.trackDelivery(id, token ?? '');
      await channel.ready;
      attempt = 0; // handshake succeeded — reset backoff

      await for (final message in channel.stream) {
        final map = jsonDecode(message as String) as Map<String, dynamic>;
        // Two frame kinds share the channel: lifecycle "event"s and live
        // "location" pings from the assigned rider's heartbeat.
        if (map['type'] == 'location') {
          final lat = (map['lat'] as num?)?.toDouble();
          final lng = (map['lng'] as num?)?.toDouble();
          if (lat != null && lng != null) {
            lastPosition = LatLng(lat, lng);
            yield TrackingState(
              status: lastStatus,
              riderPosition: lastPosition,
              connection: TrackingConnection.live,
              deliveredStopIds: {...deliveredStops},
            );
          }
          continue;
        }

        // A waypoint was delivered (multi-drop) — advance the progress list
        // without touching the overall lifecycle status.
        if (map['type'] == 'stop_delivered') {
          final stopId = map['stop_id'] as String?;
          if (stopId != null) deliveredStops.add(stopId);
          yield TrackingState(
            status: lastStatus,
            riderPosition: lastPosition,
            connection: TrackingConnection.live,
            deliveredStopIds: {...deliveredStops},
          );
          continue;
        }

        final status = DeliveryStatus.fromString(map['status'] as String);
        lastStatus = status;
        yield TrackingState(
          status: status,
          riderPosition: lastPosition,
          connection: TrackingConnection.live,
          deliveredStopIds: {...deliveredStops},
        );
        // Delivered/cancelled are terminal — no further updates will arrive, so
        // stop here rather than churning through reconnect attempts.
        if (status == DeliveryStatus.delivered ||
            status == DeliveryStatus.cancelled) {
          return;
        }
      }
    } catch (_) {
      // Handshake failed or the stream errored mid-flight; fall through to the
      // backoff + reconnect below.
    }

    await channel?.sink.close();
    attempt++;
    yield TrackingState(
      status: lastStatus,
      riderPosition: lastPosition,
      connection: TrackingConnection.offline,
      deliveredStopIds: {...deliveredStops},
    );
    await Future<void>.delayed(_reconnectDelay(attempt));
  }
});

/// Exponential backoff (1s, 2s, 4s, …) capped at 30s so a long outage doesn't
/// hammer the server but still recovers quickly from a brief blip.
Duration _reconnectDelay(int attempt) {
  final seconds = (1 << (attempt - 1)).clamp(1, 30);
  return Duration(seconds: seconds);
}

/// The next lifecycle step (used by the demo "advance" control while the rider
/// app is stubbed). Returns null when the delivery is complete.
DeliveryStatus? nextStatus(DeliveryStatus current) => switch (current) {
      DeliveryStatus.pending => DeliveryStatus.accepted,
      DeliveryStatus.accepted => DeliveryStatus.pickedUp,
      DeliveryStatus.pickedUp => DeliveryStatus.inTransit,
      DeliveryStatus.inTransit => DeliveryStatus.delivered,
      _ => null,
    };
