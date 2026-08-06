import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../features/account/presentation/account_screen.dart';
import '../../features/account/presentation/edit_profile_screen.dart';
import '../../features/activity/presentation/activity_screen.dart';
import '../../features/auth/domain/auth_entities.dart';
import '../../features/auth/presentation/auth_controller.dart';
import '../../features/auth/presentation/otp_screen.dart';
import '../../features/auth/presentation/phone_screen.dart';
import '../../features/auth/presentation/welcome_screen.dart';
import '../../features/booking/presentation/add_drop_screen.dart';
import '../../features/booking/presentation/confirm_pay_screen.dart';
import '../../features/booking/presentation/package_screen.dart';
import '../../features/booking/presentation/route_screen.dart';
import '../../features/booking/presentation/schedule_screen.dart';
import '../../features/booking/presentation/stops_screen.dart';
import '../../features/home/presentation/home_screen.dart';
import '../../features/notifications/presentation/notifications_screen.dart';
import '../../features/onboarding/presentation/name_screen.dart';
import '../../features/onboarding/presentation/permission_onboarding_screen.dart';
import '../../features/onboarding/presentation/terms_consent_screen.dart';
import '../../features/booking/domain/entities.dart';
import '../../features/disputes/presentation/report_problem_screen.dart';
import '../../features/payment_methods/presentation/add_payment_method_screen.dart';
import '../../features/payment_methods/presentation/payment_methods_screen.dart';
import '../../features/rider/presentation/rider_earnings_screen.dart';
import '../../features/rider/presentation/rider_home_screen.dart';
import '../../features/rider/presentation/rider_job_loader.dart';
import '../../features/rider/presentation/rider_job_screen.dart';
import '../../features/support/domain/legal_content.dart';
import '../../features/support/presentation/help_support_screen.dart';
import '../../features/support/presentation/legal_screen.dart';
import '../../features/tracking/presentation/tracking_screen.dart';
import '../../features/verification/presentation/verification_screen.dart';
import 'splash_screen.dart';

const _authRoutes = {'/welcome', '/phone', '/otp'};

/// Reachable both logged in (Account → Support) and logged out (the links on
/// the phone screen) — the redirect leaves these alone in either state.
const _publicRoutes = {'/legal/terms', '/legal/privacy'};

/// The app router. Redirects react to auth state changes via [refreshListenable].
final routerProvider = Provider<GoRouter>((ref) {
  final refresh = ValueNotifier<int>(0);
  // Only redirect-relevant changes bump the router; refreshing on every user
  // object change (e.g. a profile edit) races with in-flight pops.
  ref.listen(authControllerProvider, (prev, next) {
    if (prev?.isAuthenticated != next.isAuthenticated ||
        prev?.initializing != next.initializing ||
        prev?.needsTerms != next.needsTerms ||
        prev?.needsProfile != next.needsProfile ||
        prev?.needsOnboarding != next.needsOnboarding ||
        prev?.user?.role != next.user?.role) {
      refresh.value++;
    }
  });
  ref.onDispose(refresh.dispose);

  return GoRouter(
    initialLocation: '/',
    refreshListenable: refresh,
    redirect: (context, state) {
      final auth = ref.read(authControllerProvider);
      final loc = state.matchedLocation;

      if (auth.initializing) return loc == '/' ? null : '/';

      final loggedIn = auth.isAuthenticated;
      // Freshly signed-up users are detoured through the one-time onboarding —
      // first accepting the terms, then their name, then the permission
      // primers — before they can reach any authenticated screen. Consent
      // comes first so it gates the whole account, and existing users are
      // re-detoured here whenever the terms version is bumped.
      // Role is the app's mode, so it has to survive a restart: a rider who
      // relaunches belongs on the rider home, not the sender's booking screen.
      // Without this they land on /home with no way to go online except
      // toggling the role twice from Account.
      final home = auth.needsTerms
          ? '/onboarding/terms'
          : auth.needsProfile
              ? '/onboarding/name'
              : auth.needsOnboarding
                  ? '/onboarding'
                  : auth.user?.role == UserRole.rider
                      ? '/rider'
                      : '/home';
      if (loc == '/') return loggedIn ? home : '/welcome';
      if (_publicRoutes.contains(loc)) return null;

      final goingToAuth = _authRoutes.contains(loc);
      if (!loggedIn && !goingToAuth) return '/welcome';
      if (loggedIn && goingToAuth) return home;
      if (loc == '/onboarding/terms' ||
          loc == '/onboarding/name' ||
          loc == '/onboarding') {
        return loc == home ? null : home;
      }
      if (loggedIn &&
          (auth.needsTerms || auth.needsProfile || auth.needsOnboarding)) {
        return home;
      }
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
      GoRoute(
        path: '/onboarding/terms',
        builder: (_, __) => const TermsConsentScreen(),
      ),
      GoRoute(
        path: '/onboarding/name',
        builder: (_, __) => const NameScreen(),
      ),
      GoRoute(
        path: '/onboarding',
        builder: (_, __) => const PermissionOnboardingScreen(),
      ),
      GoRoute(path: '/home', builder: (_, __) => const HomeScreen()),
      GoRoute(path: '/activity', builder: (_, __) => const ActivityScreen()),
      GoRoute(path: '/account', builder: (_, __) => const AccountScreen()),
      GoRoute(path: '/account/edit', builder: (_, __) => const EditProfileScreen()),
      GoRoute(
        path: '/account/payment-methods',
        builder: (_, __) => const PaymentMethodsScreen(),
      ),
      GoRoute(
        path: '/account/payment-methods/add',
        builder: (_, __) => const AddPaymentMethodScreen(),
      ),
      GoRoute(path: '/account/help', builder: (_, __) => const HelpSupportScreen()),
      GoRoute(
        path: '/notifications',
        builder: (_, __) => const NotificationsScreen(),
      ),
      GoRoute(
        path: '/legal/terms',
        builder: (_, __) => const LegalScreen(doc: termsOfService),
      ),
      GoRoute(
        path: '/legal/privacy',
        builder: (_, __) => const LegalScreen(doc: privacyPolicy),
      ),
      GoRoute(path: '/book/route', builder: (_, __) => const RouteScreen()),
      GoRoute(path: '/book/package', builder: (_, __) => const PackageScreen()),
      GoRoute(path: '/book/stops', builder: (_, __) => const StopsScreen()),
      GoRoute(path: '/book/stops/add', builder: (_, __) => const AddDropScreen()),
      GoRoute(path: '/book/schedule', builder: (_, __) => const ScheduleScreen()),
      GoRoute(path: '/book/confirm', builder: (_, __) => const ConfirmPayScreen()),
      GoRoute(
        path: '/track/:id',
        builder: (_, state) => TrackingScreen(deliveryId: state.pathParameters['id']!),
      ),
      GoRoute(
        path: '/report/:id',
        builder: (_, state) =>
            ReportProblemScreen(deliveryId: state.pathParameters['id']!),
      ),
      GoRoute(path: '/rider', builder: (_, __) => const RiderHomeScreen()),
      GoRoute(
        path: '/rider/earnings',
        builder: (_, __) => const RiderEarningsScreen(),
      ),
      GoRoute(
        path: '/rider/verification',
        builder: (_, __) => const VerificationScreen(),
      ),
      GoRoute(
        path: '/rider/job/:id',
        builder: (context, state) {
          // The accepted Delivery is passed through so the rider screen doesn't
          // need the sender-only GET /deliveries/{id}. Without it (a cold
          // restart or deep link), re-hydrate via the rider-scoped active-job
          // endpoint instead of losing the job.
          final delivery = state.extra;
          if (delivery is Delivery) return RiderJobScreen(delivery: delivery);
          return const RiderJobLoader();
        },
      ),
    ],
  );
});
