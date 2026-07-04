import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../booking/domain/entities.dart';
import '../../booking/presentation/booking_controller.dart';

/// The sender's deliveries for the Activity tab, newest first. autoDispose so it
/// refetches whenever the tab is entered; refresh the `.future` to pull-to-refresh.
final deliveriesListProvider =
    FutureProvider.autoDispose<List<Delivery>>((ref) {
  return ref.read(deliveryRepositoryProvider).listDeliveries();
});
