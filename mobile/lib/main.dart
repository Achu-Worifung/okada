import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/config/app_config.dart';
import 'core/location/maps_loader.dart';
import 'core/notifications/local_notifications.dart';
import 'core/providers/providers.dart';
import 'core/router/app_router.dart';
import 'core/theme/app_theme.dart';
import 'features/auth/presentation/auth_controller.dart';
import 'features/notifications/presentation/notifications_controller.dart';

/// Handles data pushes that arrive while the app is backgrounded/terminated.
/// Notification-payload pushes are shown by the OS automatically; this exists so
/// the isolate is registered and data-only offer pings don't get dropped.
@pragma('vm:entry-point')
Future<void> _firebaseBackgroundHandler(RemoteMessage message) async {}

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // On web, load the Maps JS SDK with the build-time key before the first map
  // renders. No-op on other platforms (configured natively).
  await loadMapsSdk(AppConfig.mapSdkApiKey);
  // Push is optional: if Firebase isn't configured for this platform/build,
  // the app runs fine on the WebSocket alone.
  try {
    await Firebase.initializeApp();
    FirebaseMessaging.onBackgroundMessage(_firebaseBackgroundHandler);
    await LocalNotifications.instance.init();
  } catch (_) {}
  runApp(const ProviderScope(child: SomaApp()));
}

class SomaApp extends ConsumerWidget {
  const SomaApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(routerProvider);
    // Register this device for push the moment the user becomes authenticated,
    // and route notification taps: offers land on the rider screen, status
    // updates on the delivery's live tracking.
    ref.listen(authControllerProvider, (prev, next) {
      if (next.user != null && prev?.user == null) {
        ref.read(pushServiceProvider)
          ..syncToken()
          ..wireMessageHandlers(
            onOpened: (data) {
              final type = data['type'];
              final deliveryId = data['delivery_id'];
              if (type == 'offer') {
                router.go('/rider');
              } else if (type == 'status' && deliveryId is String) {
                router.go('/track/$deliveryId');
              }
            },
            // A push landing while the app is open means a fresh inbox row —
            // refetch so the bell badge updates without a Home remount.
            onForeground: (_) => ref.invalidate(inboxProvider),
          );
      }
    });
    return MaterialApp.router(
      title: 'Soma',
      debugShowCheckedModeBanner: false,
      theme: SomaTheme.light(),
      // Light-locked on purpose, not by omission: SomaTheme.dark() exists and
      // is themed, but the screens still read colour from const SomaColors
      // members rather than from the theme, so ThemeMode.system would darken
      // the scaffold and leave the content light. Flip this to .system once
      // those reads go through the theme.
      themeMode: ThemeMode.light,
      routerConfig: router,
    );
  }
}
