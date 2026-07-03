import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/config/app_config.dart';
import 'core/location/maps_loader.dart';
import 'core/router/app_router.dart';
import 'core/theme/app_theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // On web, load the Maps JS SDK with the build-time key before the first map
  // renders. No-op on other platforms (configured natively).
  await loadMapsSdk(AppConfig.mapSdkApiKey);
  runApp(const ProviderScope(child: SomaApp()));
}

class SomaApp extends ConsumerWidget {
  const SomaApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(routerProvider);
    return MaterialApp.router(
      title: 'Soma',
      debugShowCheckedModeBanner: false,
      theme: SomaTheme.light(),
      routerConfig: router,
    );
  }
}
