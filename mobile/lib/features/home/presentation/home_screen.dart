import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/soma_map.dart';
import '../../../shared/widgets/place_tile.dart';
import '../../../shared/widgets/soma_bottom_nav.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../booking/presentation/booking_controller.dart';
import '../../notifications/presentation/notifications_controller.dart';
import '../../shop/presentation/shop_controller.dart';
import 'home_controller.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/skeleton.dart';

/// Screen 04 — sender home: map, greeting, and the destination search sheet.
class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  void _startBooking(WidgetRef ref, BuildContext context) {
    ref.read(bookingControllerProvider.notifier).reset();
    context.push('/book/route');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final user = ref.watch(authControllerProvider).user;
    final recents = ref.watch(recentPlacesProvider);
    final nearby = ref.watch(nearbyRidersProvider).maybeWhen(
          data: (riders) => {for (final r in riders) r.userId: r.position},
          orElse: () => <String, LatLng>{},
        );
    final storePins = ref.watch(storesProvider).maybeWhen(
          data: (stores) => {
            for (final s in stores)
              if (s.lat != null && s.lng != null)
                s.id: LatLng(s.lat!, s.lng!),
          },
          orElse: () => <String, LatLng>{},
        );

    return Scaffold(
      bottomNavigationBar: SomaBottomNav(
        currentIndex: 0,
        onTap: (index) {
          if (index == 1) context.go('/activity');
          if (index == 2) context.go('/account');
        },
      ),
      body: Stack(
        children: [
          Positioned.fill(
            child: SomaMap(
              nearbyRiders: nearby,
              stores: storePins,
              onStoreTap: (id) => context.push('/shop/store/$id'),
              // Clears the notification bell, which already owns this corner.
              recenterPadding: const EdgeInsets.only(top: 64, right: 18),
            ),
          ),
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(18, 10, 18, 0),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Flexible(
                    child: _GreetingChip(
                      initial: user?.displayInitial ?? 'S',
                      name: user?.name ?? 'there',
                    ),
                  ),
                  const SizedBox(width: 12),
                  const _NotificationBell(),
                ],
              ),
            ),
          ),
          Align(
            alignment: Alignment.bottomCenter,
            child: Container(
              width: double.infinity,
              decoration: BoxDecoration(
                color: context.soma.surface,
                borderRadius: BorderRadius.vertical(top: Radius.circular(26)),
              ),
              child: SafeArea(
                top: false,
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(22, 12, 22, 16),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Container(
                        width: 38,
                        height: 5,
                        decoration: BoxDecoration(
                          color: context.soma.border,
                          borderRadius: BorderRadius.circular(3),
                        ),
                      ),
                      const SizedBox(height: 16),
                      InkWell(
                        onTap: () => _startBooking(ref, context),
                        borderRadius: BorderRadius.circular(
                          SomaSpacing.radiusButton,
                        ),
                        child: Container(
                          height: SomaSpacing.fieldHeight,
                          padding: const EdgeInsets.symmetric(horizontal: 16),
                          decoration: BoxDecoration(
                            color: context.soma.surfaceRaised,
                            borderRadius: BorderRadius.circular(
                              SomaSpacing.radiusButton,
                            ),
                          ),
                          child: Row(
                            children: [
                              Icon(
                                Icons.search,
                                color: context.soma.textSecondary,
                                size: 20,
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Text(
                                  "Where's your package going?",
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: context.text.label.copyWith(
                                    color: context.soma.textSlate,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 10),
                      // Second entry point: shop from stores and order items,
                      // delivered by the same rider network as a package.
                      InkWell(
                        onTap: () => context.push('/shop'),
                        borderRadius: BorderRadius.circular(
                          SomaSpacing.radiusButton,
                        ),
                        child: Container(
                          height: SomaSpacing.fieldHeight,
                          padding: const EdgeInsets.symmetric(horizontal: 16),
                          decoration: BoxDecoration(
                            color: context.soma.surfaceRaised,
                            borderRadius: BorderRadius.circular(
                              SomaSpacing.radiusButton,
                            ),
                          ),
                          child: Row(
                            children: [
                              Icon(
                                Icons.storefront_outlined,
                                color: context.soma.textSecondary,
                                size: 20,
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Text(
                                  'Shop from stores',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: context.text.label.copyWith(
                                    color: context.soma.textSlate,
                                  ),
                                ),
                              ),
                              Icon(
                                Icons.chevron_right,
                                color: context.soma.textMuted,
                                size: 20,
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 8),
                      recents.when(
                        // Recent places land in the same rows they load
                        // into, so the section doesn't resize under the thumb.
                        loading: () => const SkeletonRows(
                          count: 3,
                          leadingSize: 34,
                          padding: EdgeInsets.symmetric(
                            horizontal: 4,
                            vertical: 12,
                          ),
                        ),
                        error: (_, __) => const SizedBox.shrink(),
                        data: (places) => Column(
                          children: [
                            for (final place in places.take(2))
                              PlaceTile(
                                title: place.title,
                                subtitle: place.subtitle,
                                icon: Icons.history,
                                onTap: () => _startBooking(ref, context),
                              ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// The bell: opens the notification inbox and shows the unread-count badge.
/// Mounting it (i.e. every time Home appears) refreshes the count.
class _NotificationBell extends ConsumerStatefulWidget {
  const _NotificationBell();

  @override
  ConsumerState<_NotificationBell> createState() => _NotificationBellState();
}

class _NotificationBellState extends ConsumerState<_NotificationBell> {
  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      if (mounted) ref.invalidate(inboxProvider);
    });
  }

  @override
  Widget build(BuildContext context) {
    final unread = ref.watch(unreadCountProvider);
    return Semantics(
      button: true,
      label: unread > 0 ? 'Notifications, $unread unread' : 'Notifications',
      child: InkWell(
        customBorder: const CircleBorder(),
        onTap: () => context.push('/notifications'),
        child: SizedBox(
          width: 44,
          height: 44,
          child: Stack(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: context.soma.surface,
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  Icons.notifications_none,
                  color: context.soma.ink,
                  size: 20,
                ),
              ),
              if (unread > 0)
                Positioned(
                  top: 2,
                  right: 2,
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 5,
                      vertical: 2,
                    ),
                    decoration: BoxDecoration(
                      color: context.soma.danger,
                      borderRadius: BorderRadius.circular(9),
                      // Punches the badge out of the bell behind it, so it
                      // reads as separate on either scheme's surface.
                      border: Border.all(color: context.soma.surface, width: 1.5),
                    ),
                    constraints: const BoxConstraints(minWidth: 17),
                    child: Text(
                      unread > 9 ? '9+' : '$unread',
                      textAlign: TextAlign.center,
                      style: context.text.small.copyWith(
                        color: context.soma.onDanger,
                        fontWeight: FontWeight.w800,
                        fontSize: 10,
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _GreetingChip extends StatelessWidget {
  const _GreetingChip({required this.initial, required this.name});

  final String initial;
  final String name;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(6, 6, 14, 6),
      decoration: BoxDecoration(
        color: context.soma.surface,
        borderRadius: BorderRadius.circular(30),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          CircleAvatar(
            radius: 18,
            backgroundColor: context.soma.primary,
            child: Text(
              initial,
              style: context.text.label.copyWith(color: context.soma.onPrimary),
            ),
          ),
          const SizedBox(width: 10),
          Flexible(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Good day', style: context.text.small),
                Text(
                  name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.labelBold,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
