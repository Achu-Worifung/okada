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
import '../../features/rider/presentation/rider_intent_controller.dart';
import '../../features/rider/presentation/rider_job_loader.dart';
import '../../features/rider/presentation/rider_job_screen.dart';
import '../../features/rider/presentation/rider_start_screen.dart';
import '../../features/shop/presentation/cart_screen.dart';
import '../../features/shop/presentation/checkout_screen.dart';
import '../../features/shop/presentation/delivery_address_screen.dart';
import '../../features/shop/presentation/order_status_screen.dart';
import '../../features/shop/presentation/orders_screen.dart';
import '../../features/shop/presentation/search_screen.dart';
import '../../features/shop/presentation/store_screen.dart';
import '../../features/shop/presentation/stores_screen.dart';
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

/// Where a session belongs, given everything the router knows about it.
///
/// Pulled out of the [GoRouter] closure so it can be exercised directly. The
/// alternative is asserting on destinations by pumping the real router, which
/// builds whichever screen it lands on — and the interesting destinations here
/// are the map, the socket and the uploader. That made the one piece of logic
/// most likely to strand a user the one piece hardest to test.
///
/// Returns null to stay put. [riderIntent] is null while the flag is still
/// being read off disk.
String? somaRedirect({
  required AuthState auth,
  required bool? riderIntent,
  required String loc,
}) {
  // Null means the intent flag hasn't been read off disk yet. Holding at the
  // splash for it costs a frame or two and buys a resuming rider a single,
  // correct destination instead of /home followed by a yank.
  if (auth.initializing || riderIntent == null) {
    return loc == '/' ? null : '/';
  }

  final loggedIn = auth.isAuthenticated;
  // Freshly signed-up users are detoured through the one-time onboarding —
  // first accepting the terms, then their name, then the permission primers —
  // before they can reach any authenticated screen. Consent comes first so it
  // gates the whole account, and existing users are re-detoured here whenever
  // the terms version is bumped.
  // Role is the app's mode, so it has to survive a restart: a rider who
  // relaunches belongs on the rider home, not the sender's booking screen.
  // Without this they land on /home with no way to go online except toggling
  // the role twice from Account.
  // Rider intent sits *after* the sign-up gates and *before* the role check,
  // and both positions are deliberate. After, because a new rider still owes us
  // consent, a name and the permission primers first. Before, because the intro
  // is what commits `role = rider` — at this point the account is still a
  // sender's, so reading the role here would route them to the sender home and
  // strand the intent one screen short of the door.
  final home = auth.needsTerms
      ? '/onboarding/terms'
      : auth.needsProfile
          ? '/onboarding/name'
          : auth.needsOnboarding
              ? '/onboarding'
              : riderIntent
                  ? '/rider/start'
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
  // The intro is valid only while the flag is pending, and this is the half of
  // that rule that lets go of the user. Spending the flag — "Start
  // verification" or "Not now" — recomputes `home` and moves them off it. Both
  // controller calls set `state` before awaiting storage, so this has already
  // run by the time the screen pushes the uploader: it lands on `/rider`, and
  // Back from a half-filled form reaches the rider home rather than the intro.
  if (loggedIn && loc == '/rider/start' && !riderIntent) return home;
  // The other half: the flag is the gate wherever the user was standing when it
  // was set, which is what lets Account → Switch role be a single call with no
  // navigation of its own. It also means Back cannot escape the intro, so that
  // screen owes the user an explicit way out; see "Not now".
  if (loggedIn && riderIntent && loc != '/rider/start') return home;
  return null;
}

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
  // Declaring rider intent has to move the router on its own, because that is
  // the whole mechanism: the two doors into the flow set a flag and nothing
  // else, and this is what turns the flag into a destination.
  ref.listen(riderIntentProvider, (prev, next) {
    if (prev != next) refresh.value++;
  });
  ref.onDispose(refresh.dispose);

  return GoRouter(
    initialLocation: '/',
    refreshListenable: refresh,
    redirect: (context, state) => somaRedirect(
      auth: ref.read(authControllerProvider),
      riderIntent: ref.read(riderIntentProvider),
      loc: state.matchedLocation,
    ),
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
      // Shop / marketplace ordering.
      GoRoute(path: '/shop', builder: (_, __) => const StoresScreen()),
      GoRoute(path: '/shop/search', builder: (_, __) => const SearchScreen()),
      GoRoute(path: '/shop/orders', builder: (_, __) => const OrdersScreen()),
      GoRoute(path: '/shop/cart', builder: (_, __) => const CartScreen()),
      GoRoute(path: '/shop/checkout', builder: (_, __) => const CheckoutScreen()),
      GoRoute(
        path: '/shop/checkout/address',
        builder: (_, __) => const DeliveryAddressScreen(),
      ),
      GoRoute(
        path: '/shop/store/:id',
        builder: (_, state) =>
            StoreScreen(storeId: state.pathParameters['id']!),
      ),
      GoRoute(
        path: '/shop/order/:id',
        builder: (_, state) => OrderStatusScreen(
          orderId: state.pathParameters['id']!,
          // Checkout appends `?placed=1` on the push that follows a successful
          // submit, so the screen can mark the arrival once rather than
          // celebrating on every visit.
          justPlaced: state.uri.queryParameters['placed'] == '1',
        ),
      ),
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
        path: '/rider/start',
        builder: (_, __) => const RiderStartScreen(),
      ),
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
