import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../booking/domain/entities.dart';
import '../../booking/presentation/booking_controller.dart';

/// Recent/suggested destinations shown on the home sheet.
final recentPlacesProvider = FutureProvider.autoDispose<List<PlaceSuggestion>>((ref) {
  return ref.read(deliveryRepositoryProvider).autocomplete('');
});
