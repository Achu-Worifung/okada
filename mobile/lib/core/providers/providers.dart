import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/calls/data/calls_api.dart';
import '../location/location_service.dart';
import '../network/dio_client.dart';
import '../network/ws_client.dart';
import '../notifications/notifications_api.dart';
import '../notifications/push_service.dart';
import '../permissions/app_permissions.dart';
import '../storage/cart_storage.dart';
import '../storage/nudge_storage.dart';
import '../storage/onboarding_storage.dart';
import '../storage/recent_recipients_storage.dart';
import '../storage/rider_intent_storage.dart';
import '../storage/terms_progress_storage.dart';
import '../storage/token_storage.dart';

/// Application-wide singletons composed via Riverpod (the DI container).
final tokenStorageProvider = Provider<TokenStorage>((ref) => TokenStorage());

final onboardingStorageProvider =
    Provider<OnboardingStorage>((ref) => OnboardingStorage());

final nudgeStorageProvider = Provider<NudgeStorage>((ref) => NudgeStorage());

/// Location and notification permissions. Overridden in tests that need to
/// drive a branch the plugin can't reach under `flutter test`.
final appPermissionsProvider =
    Provider<AppPermissions>((ref) => const AppPermissions());

final recentRecipientsStorageProvider =
    Provider<RecentRecipientsStorage>((ref) => RecentRecipientsStorage());

final termsProgressStorageProvider =
    Provider<TermsProgressStorage>((ref) => TermsProgressStorage());

final riderIntentStorageProvider =
    Provider<RiderIntentStorage>((ref) => RiderIntentStorage());

final cartStorageProvider = Provider<CartStorage>((ref) => CartStorage());

final dioProvider = Provider<Dio>(
  (ref) => DioClient.create(ref.read(tokenStorageProvider)),
);

final wsClientProvider = Provider<WsClient>((ref) => WsClient());

final locationServiceProvider =
    Provider<LocationService>((ref) => const LocationService());

final notificationsApiProvider =
    Provider<NotificationsApi>((ref) => NotificationsApi(ref.read(dioProvider)));

final callsApiProvider =
    Provider<CallsApi>((ref) => CallsApi(ref.read(dioProvider)));

final pushServiceProvider = Provider<PushService>(
  (ref) => PushService(ref.read(notificationsApiProvider)),
);
