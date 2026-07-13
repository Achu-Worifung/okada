import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart' show mapEquals;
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

/// A per-package progress update pushed over the tracking channel whenever a
/// rider picks up or delivers one item — what drives the live "1 stop away"
/// copy without a full refetch.
class PackageStatusEvent {
  const PackageStatusEvent({
    required this.status,
    required this.stopsAway,
    this.deliveredAt,
  });

  final PackageStatus status;
  final int? stopsAway;
  final DateTime? deliveredAt;

  @override
  bool operator ==(Object other) =>
      other is PackageStatusEvent &&
      other.status == status &&
      other.stopsAway == stopsAway &&
      other.deliveredAt == deliveredAt;

  @override
  int get hashCode => Object.hash(status, stopsAway, deliveredAt);
}

/// A snapshot of the live tracking channel: the latest known [status], the
/// rider's last live [riderPosition] (real GPS, null until the first location
/// frame), the [connection] health, and any per-package progress received so
/// far, keyed by package id. [status] is null only before the very first
/// message, where the caller falls back to the delivery's fetched status.
class TrackingState {
  const TrackingState({
    this.status,
    this.riderPosition,
    required this.connection,
    this.packageUpdates = const {},
  });

  final DeliveryStatus? status;
  final LatLng? riderPosition;
  final TrackingConnection connection;
  final Map<String, PackageStatusEvent> packageUpdates;

  @override
  bool operator ==(Object other) =>
      other is TrackingState &&
      other.status == status &&
      other.riderPosition == riderPosition &&
      other.connection == connection &&
      mapEquals(other.packageUpdates, packageUpdates);

  @override
  int get hashCode => Object.hash(
        status,
        riderPosition,
        connection,
        Object.hashAllUnordered(
          packageUpdates.entries.map((e) => Object.hash(e.key, e.value)),
        ),
      );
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
  var packageUpdates = const <String, PackageStatusEvent>{};

  while (true) {
    yield TrackingState(
      status: lastStatus,
      riderPosition: lastPosition,
      packageUpdates: packageUpdates,
      connection: attempt == 0
          ? TrackingConnection.connecting
          : TrackingConnection.reconnecting,
    );

    try {
      channel = wsClient.trackDelivery(id, token ?? '');
      await channel.ready;
      attempt = 0; // handshake succeeded — reset backoff

      await for (final message in channel.stream) {
        final map = jsonDecode(message as String) as Map<String, dynamic>;
        // Three frame kinds share the channel: lifecycle "event"s, live
        // "location" pings from the assigned rider's heartbeat, and per-item
        // "package_event"s (picked up / delivered at a stop).
        if (map['type'] == 'location') {
          final lat = (map['lat'] as num?)?.toDouble();
          final lng = (map['lng'] as num?)?.toDouble();
          if (lat != null && lng != null) {
            lastPosition = LatLng(lat, lng);
            yield TrackingState(
              status: lastStatus,
              riderPosition: lastPosition,
              packageUpdates: packageUpdates,
              connection: TrackingConnection.live,
            );
          }
          continue;
        }

        if (map['type'] == 'package_event') {
          final packageId = map['package_id'] as String;
          packageUpdates = {
            ...packageUpdates,
            packageId: PackageStatusEvent(
              status: PackageStatus.fromString(map['status'] as String),
              stopsAway: map['stops_away'] as int?,
              deliveredAt: map['delivered_at'] != null
                  ? DateTime.tryParse(map['delivered_at'] as String)
                  : null,
            ),
          };
          yield TrackingState(
            status: lastStatus,
            riderPosition: lastPosition,
            packageUpdates: packageUpdates,
            connection: TrackingConnection.live,
          );
          continue;
        }

        final status = DeliveryStatus.fromString(map['status'] as String);
        lastStatus = status;
        yield TrackingState(
          status: status,
          riderPosition: lastPosition,
          packageUpdates: packageUpdates,
          connection: TrackingConnection.live,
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
      packageUpdates: packageUpdates,
      connection: TrackingConnection.offline,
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

/// The next trip-level lifecycle step (used by the demo "advance" control
/// while the rider app is stubbed). Once picked up, progress is driven
/// per-package instead — see [nextUndeliveredPackage] — since the trip itself
/// now auto-completes once every item is delivered.
DeliveryStatus? nextStatus(DeliveryStatus current) => switch (current) {
      DeliveryStatus.pending => DeliveryStatus.accepted,
      DeliveryStatus.accepted => DeliveryStatus.pickedUp,
      _ => null,
    };

/// The next item on the trip still awaiting hand-off, in stop order — what
/// the demo "advance" control delivers one press at a time.
Package? nextUndeliveredPackage(List<Package> packages) {
  final pending = packages.where((p) => p.status != PackageStatus.delivered).toList()
    ..sort((a, b) => a.sequence.compareTo(b.sequence));
  return pending.isEmpty ? null : pending.first;
}
