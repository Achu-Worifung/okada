import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/booking_controller.dart';

/// One-shot fetch of the delivery's static details (route, fare, recipient).
final deliveryDetailProvider =
    FutureProvider.autoDispose.family<Delivery, String>((ref, id) {
  return ref.read(deliveryRepositoryProvider).getDelivery(id);
});

/// Live status stream over the tracking WebSocket. Replays history on connect,
/// then pushes each transition as it happens.
final trackingStatusProvider =
    StreamProvider.autoDispose.family<DeliveryStatus, String>((ref, id) async* {
  final token = await ref.read(tokenStorageProvider).read();
  final channel = ref.read(wsClientProvider).trackDelivery(id, token ?? '');
  ref.onDispose(() => channel.sink.close());

  await for (final message in channel.stream) {
    final data = jsonDecode(message as String) as Map<String, dynamic>;
    yield DeliveryStatus.fromString(data['status'] as String);
  }
});

/// The next lifecycle step (used by the demo "advance" control while the rider
/// app is stubbed). Returns null when the delivery is complete.
DeliveryStatus? nextStatus(DeliveryStatus current) => switch (current) {
      DeliveryStatus.pending => DeliveryStatus.accepted,
      DeliveryStatus.accepted => DeliveryStatus.pickedUp,
      DeliveryStatus.pickedUp => DeliveryStatus.inTransit,
      DeliveryStatus.inTransit => DeliveryStatus.delivered,
      _ => null,
    };
