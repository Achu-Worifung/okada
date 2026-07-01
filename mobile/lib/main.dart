import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/router/app_router.dart';
import 'core/theme/app_theme.dart';

void main() {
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
