import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/soma_map.dart';
import '../../../shared/widgets/place_tile.dart';
import '../../../shared/widgets/soma_bottom_nav.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../booking/presentation/booking_controller.dart';
import 'home_controller.dart';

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
          Positioned.fill(child: SomaMap(nearbyRiders: nearby)),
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
                  Semantics(
                    button: true,
                    label: 'Notifications',
                    child: Container(
                      width: 44,
                      height: 44,
                      decoration: const BoxDecoration(
                        color: Colors.white,
                        shape: BoxShape.circle,
                      ),
                      child: const Icon(
                        Icons.notifications_none,
                        color: SomaColors.ink,
                        size: 20,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
          Align(
            alignment: Alignment.bottomCenter,
            child: Container(
              width: double.infinity,
              decoration: const BoxDecoration(
                color: SomaColors.surface,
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
                          color: SomaColors.border,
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
                            color: SomaColors.bgSoft,
                            borderRadius: BorderRadius.circular(
                              SomaSpacing.radiusButton,
                            ),
                          ),
                          child: Row(
                            children: [
                              const Icon(
                                Icons.search,
                                color: SomaColors.textSecondary,
                                size: 20,
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Text(
                                  "Where's your package going?",
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: SomaText.label.copyWith(
                                    color: SomaColors.textSlate,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 8),
                      recents.when(
                        loading: () => const Padding(
                          padding: EdgeInsets.all(16),
                          child: CircularProgressIndicator(
                            color: SomaColors.primary,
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

class _GreetingChip extends StatelessWidget {
  const _GreetingChip({required this.initial, required this.name});

  final String initial;
  final String name;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(6, 6, 14, 6),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(30),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          CircleAvatar(
            radius: 18,
            backgroundColor: SomaColors.primary,
            child: Text(
              initial,
              style: SomaText.label.copyWith(color: Colors.white),
            ),
          ),
          const SizedBox(width: 10),
          Flexible(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Good day', style: SomaText.small),
                Text(
                  name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: SomaText.labelBold,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
