import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
import '../data/verification_api.dart';
import '../domain/verification.dart';

final verificationApiProvider =
    Provider<VerificationApi>((ref) => VerificationApi(ref.read(dioProvider)));

/// The rider's verification dashboard. Invalidated after each upload and when
/// the rider home checks whether the rider may go online.
final verificationProvider = FutureProvider<Verification>(
  (ref) => ref.read(verificationApiProvider).fetch(),
);
