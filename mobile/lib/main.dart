import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/config/app_config.dart';
import 'core/location/maps_loader.dart';
import 'core/providers/providers.dart';
import 'core/router/app_router.dart';
import 'core/theme/app_theme.dart';
import 'features/auth/presentation/auth_controller.dart';

/// Where a tapped push should take the user, from its `data` payload. Sender
/// status pushes open that delivery's live tracking; a rider's offer push opens
/// rider home, where the live offer stream re-presents any still-valid request.
/// Unknown or malformed payloads route nowhere.
String? _routeForPush(Map<String, dynamic> data) {
  switch (data['type']) {
    case 'status':
      final id = data['delivery_id'];
      return id is String && id.isNotEmpty ? '/track/$id' : null;
    case 'offer':
      return '/rider';
    default:
      return null;
  }
}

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
  } catch (_) {}
  runApp(const ProviderScope(child: SomaApp()));
}

class SomaApp extends ConsumerStatefulWidget {
  const SomaApp({super.key});

  @override
  ConsumerState<SomaApp> createState() => _SomaAppState();
}

class _SomaAppState extends ConsumerState<SomaApp> {
  /// A tap target captured before auth resolved (cold start via a notification),
  /// navigated to once the user is authenticated so the deep link isn't lost.
  String? _pendingRoute;

  @override
  void initState() {
    super.initState();
    _wirePushTaps();
  }

  /// Route the two ways a tapped push reaches a running or cold-started app:
  /// [onMessageOpenedApp] (tapped from background) and [getInitialMessage]
  /// (tapped from terminated). Fail-soft — no Firebase, no tap routing.
  Future<void> _wirePushTaps() async {
    try {
      FirebaseMessaging.onMessageOpenedApp.listen(_handleTap);
      final initial = await FirebaseMessaging.instance.getInitialMessage();
      if (initial != null) _handleTap(initial);
    } catch (_) {}
  }

  void _handleTap(RemoteMessage message) {
    final route = _routeForPush(message.data);
    if (route == null) return;
    final auth = ref.read(authControllerProvider);
    if (auth.isAuthenticated && !auth.initializing) {
      ref.read(routerProvider).go(route);
    } else {
      // Auth not ready yet (cold start) — defer until it resolves.
      _pendingRoute = route;
    }
  }

  @override
  Widget build(BuildContext context) {
    final router = ref.watch(routerProvider);
    ref.listen(authControllerProvider, (prev, next) {
      // Register this device for push the moment the user becomes authenticated.
      if (next.user != null && prev?.user == null) {
        ref.read(pushServiceProvider).syncToken();
      }
      // Flush a deep link that arrived before auth was ready.
      final pending = _pendingRoute;
      if (pending != null && next.isAuthenticated && !next.initializing) {
        _pendingRoute = null;
        ref.read(routerProvider).go(pending);
      }
    });
    return MaterialApp.router(
      title: 'Soma',
      debugShowCheckedModeBanner: false,
      theme: SomaTheme.light(),
      routerConfig: router,
    );
  }
}
