import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
import '../data/disputes_api.dart';
import '../domain/dispute.dart';

/// DI wiring for the disputes feature.
final disputesApiProvider =
    Provider<DisputesApi>((ref) => DisputesApi(ref.read(dioProvider)));

/// The caller's disputes, newest first — feeds the "already reported" state on
/// the tracking screen so a sender doesn't file twice.
final myDisputesProvider = FutureProvider<List<Dispute>>(
  (ref) => ref.read(disputesApiProvider).list(),
);
