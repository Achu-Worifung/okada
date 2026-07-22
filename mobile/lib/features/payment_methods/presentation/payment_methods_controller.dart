import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
import '../data/payment_methods_api.dart';
import '../domain/payment_method.dart';

final paymentMethodsApiProvider =
    Provider<PaymentMethodsApi>((ref) => PaymentMethodsApi(ref.read(dioProvider)));

/// The user's saved Mobile Money accounts, default first.
final paymentMethodsProvider =
    FutureProvider.autoDispose<List<SavedPaymentMethod>>((ref) {
  return ref.read(paymentMethodsApiProvider).list();
});
