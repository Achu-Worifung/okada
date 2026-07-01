import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../features/auth/presentation/auth_controller.dart';
import '../../features/auth/presentation/otp_screen.dart';
import '../../features/auth/presentation/phone_screen.dart';
import '../../features/auth/presentation/welcome_screen.dart';
import '../../features/booking/presentation/confirm_pay_screen.dart';
import '../../features/booking/presentation/package_screen.dart';
import '../../features/booking/presentation/route_screen.dart';
import '../../features/booking/presentation/schedule_screen.dart';
import '../../features/home/presentation/home_screen.dart';
import '../../features/rider/presentation/rider_home_screen.dart';
import '../../features/tracking/presentation/tracking_screen.dart';
import 'splash_screen.dart';

const _authRoutes = {'/welcome', '/phone', '/otp'};

/// The app router. Redirects react to auth state changes via [refreshListenable].
final routerProvider = Provider<GoRouter>((ref) {
  final refresh = ValueNotifier<int>(0);
  ref.listen(authControllerProvider, (_, __) => refresh.value++);
  ref.onDispose(refresh.dispose);

  return GoRouter(
    initialLocation: '/',
    refreshListenable: refresh,
    redirect: (context, state) {
      final auth = ref.read(authControllerProvider);
      final loc = state.matchedLocation;

      if (auth.initializing) return loc == '/' ? null : '/';

      final loggedIn = auth.isAuthenticated;
      if (loc == '/') return loggedIn ? '/home' : '/welcome';

      final goingToAuth = _authRoutes.contains(loc);
      if (!loggedIn && !goingToAuth) return '/welcome';
      if (loggedIn && goingToAuth) return '/home';
      return null;
    },
    routes: [
      GoRoute(path: '/', builder: (_, __) => const SplashScreen()),
      GoRoute(path: '/welcome', builder: (_, __) => const WelcomeScreen()),
      GoRoute(path: '/phone', builder: (_, __) => const PhoneScreen()),
      GoRoute(
        path: '/otp',
        builder: (_, state) => OtpScreen(phone: state.uri.queryParameters['phone'] ?? ''),
      ),
      GoRoute(path: '/home', builder: (_, __) => const HomeScreen()),
      GoRoute(path: '/book/route', builder: (_, __) => const RouteScreen()),
      GoRoute(path: '/book/package', builder: (_, __) => const PackageScreen()),
      GoRoute(path: '/book/schedule', builder: (_, __) => const ScheduleScreen()),
      GoRoute(path: '/book/confirm', builder: (_, __) => const ConfirmPayScreen()),
      GoRoute(
        path: '/track/:id',
        builder: (_, state) => TrackingScreen(deliveryId: state.pathParameters['id']!),
      ),
      GoRoute(path: '/rider', builder: (_, __) => const RiderHomeScreen()),
    ],
  );
});
