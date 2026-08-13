import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/config/app_config.dart';
import 'core/location/maps_loader.dart';
import 'core/notifications/local_notifications.dart';
import 'core/providers/providers.dart';
import 'core/router/app_router.dart';
import 'core/storage/theme_storage.dart';
import 'core/theme/app_theme.dart';
import 'core/theme/theme_controller.dart';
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
  // Read the saved appearance before the first frame, so a user who picked dark
  // never gets a white flash on the way to it.
  final themeMode = await ThemeStorage().read();
  runApp(
    ProviderScope(
      overrides: [initialThemeModeProvider.overrideWithValue(themeMode)],
      child: const SomaApp(),
    ),
  );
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
              final orderId = data['order_id'];
              if (type == 'offer') {
                router.go('/rider');
              } else if (type == 'status' && deliveryId is String) {
                router.go('/track/$deliveryId');
              } else if (type == 'order' && orderId is String) {
                router.go('/shop/order/$orderId');
              }
            },
            // A push landing while the app is open means a fresh inbox row —
            // refetch so the bell badge updates without a Home remount.
            onForeground: (_) => ref.invalidate(inboxProvider),
          );
      }
    });
    return MaterialApp.router(
      title: 'OkadaDrop',
      debugShowCheckedModeBanner: false,
      theme: SomaTheme.light(),
      darkTheme: SomaTheme.dark(),
      themeMode: ref.watch(themeModeProvider),
      routerConfig: router,
      builder: (context, child) {
        // The app draws its own background behind the system bars, so the bar
        // icons have to be told which scheme they are sitting on. Left alone
        // they stay dark-on-dark — the same failure as the body text.
        final theme = Theme.of(context);
        final isDark = theme.brightness == Brightness.dark;
        final iconBrightness = isDark ? Brightness.light : Brightness.dark;
        return AnnotatedRegion<SystemUiOverlayStyle>(
          value: SystemUiOverlayStyle(
            statusBarColor: Colors.transparent,
            statusBarIconBrightness: iconBrightness,
            // iOS reads this one, and inverts its meaning.
            statusBarBrightness: theme.brightness,
            systemNavigationBarColor: theme.scaffoldBackgroundColor,
            systemNavigationBarIconBrightness: iconBrightness,
          ),
          child: child ?? const SizedBox.shrink(),
        );
      },
    );
  }
}
