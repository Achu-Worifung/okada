import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../shared/widgets/soma_map.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/booking_controller.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import 'tracking_controller.dart';

/// Screens 09–12 — one screen that re-renders as the live status advances:
/// Finding a rider → On the way → In transit → Delivered.
class TrackingScreen extends ConsumerWidget {
  const TrackingScreen({super.key, required this.deliveryId});

  final String deliveryId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final detail = ref.watch(deliveryDetailProvider(deliveryId));
    final liveStatus = ref.watch(trackingStatusProvider(deliveryId));

    return detail.when(
      loading: () => const _Loading(),
      error: (e, _) => _ErrorView(message: '$e'),
      data: (delivery) {
        final status = liveStatus.maybeWhen(
          data: (s) => s,
          orElse: () => delivery.status,
        );
        final delivered = status == DeliveryStatus.delivered;

        return Scaffold(
          body: Stack(
            children: [
              Positioned.fill(
                child: delivered
                    ? const ColoredBox(color: SomaColors.primaryTint)
                    : SomaMap(
                        pickup: LatLng(
                          delivery.pickupLat,
                          delivery.pickupLng,
                        ),
                        dropoff: LatLng(
                          delivery.dropoffLat,
                          delivery.dropoffLng,
                        ),
                      ),
              ),
              Align(
                alignment: Alignment.bottomCenter,
                child: _StatusSheet(
                  delivery: delivery,
                  status: status,
                  onAdvance: () => _advance(ref, status),
                  onDone: () => context.go('/home'),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Future<void> _advance(WidgetRef ref, DeliveryStatus current) async {
    final next = nextStatus(current);
    if (next == null) return;
    await ref.read(deliveryRepositoryProvider).advanceStatus(deliveryId, next);
    // The WS pushes the new status, which re-renders the screen.
  }
}

class _StatusSheet extends StatelessWidget {
  const _StatusSheet({
    required this.delivery,
    required this.status,
    required this.onAdvance,
    required this.onDone,
  });

  final Delivery delivery;
  final DeliveryStatus status;
  final VoidCallback onAdvance;
  final VoidCallback onDone;

  ({String title, String subtitle, IconData icon}) get _copy =>
      switch (status) {
        DeliveryStatus.pending => (
          title: 'Finding a rider…',
          subtitle: 'Matching you with a nearby okada rider.',
          icon: Icons.radar,
        ),
        DeliveryStatus.accepted => (
          title: 'Rider on the way',
          subtitle: 'Your rider is heading to the pickup point.',
          icon: Icons.two_wheeler,
        ),
        DeliveryStatus.pickedUp => (
          title: 'Package picked up',
          subtitle: 'Your package is now with the rider.',
          icon: Icons.inventory_2_outlined,
        ),
        DeliveryStatus.inTransit => (
          title: 'In transit',
          subtitle: 'On the way to ${delivery.recipientName}.',
          icon: Icons.local_shipping_outlined,
        ),
        DeliveryStatus.delivered => (
          title: 'Delivered',
          subtitle: 'Delivered to ${delivery.recipientName}. Thank you!',
          icon: Icons.check_circle,
        ),
        DeliveryStatus.cancelled => (
          title: 'Cancelled',
          subtitle: 'This delivery was cancelled.',
          icon: Icons.cancel_outlined,
        ),
      };

  @override
  Widget build(BuildContext context) {
    final copy = _copy;
    final delivered = status == DeliveryStatus.delivered;

    return Container(
      width: double.infinity,
      decoration: const BoxDecoration(
        color: SomaColors.surface,
        borderRadius: BorderRadius.vertical(top: Radius.circular(26)),
      ),
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(22, 16, 22, 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    width: 52,
                    height: 52,
                    decoration: BoxDecoration(
                      color: delivered
                          ? SomaColors.primary
                          : SomaColors.primaryTint,
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Icon(
                      copy.icon,
                      color: delivered ? Colors.white : SomaColors.primary,
                      size: 26,
                    ),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(copy.title, style: SomaText.h3),
                        const SizedBox(height: 2),
                        Text(copy.subtitle, style: SomaText.caption),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 18),
              _StatusTimeline(status: status),
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: SomaColors.bgSofter,
                  borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        delivery.dropoffAddress,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: SomaText.label,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Text(
                      money(delivery.fare.totalFare),
                      style: SomaText.titleM,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              if (delivered)
                PrimaryButton(label: 'Done', onPressed: onDone)
              else
                OutlinedButton(
                  onPressed: onAdvance,
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size.fromHeight(52),
                    side: const BorderSide(
                      color: SomaColors.border,
                      width: 1.5,
                    ),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(
                        SomaSpacing.radiusButton,
                      ),
                    ),
                  ),
                  child: Text(
                    'Advance status (demo)',
                    style: SomaText.label.copyWith(
                      color: SomaColors.textSecondary,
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

class _StatusTimeline extends StatelessWidget {
  const _StatusTimeline({required this.status});

  final DeliveryStatus status;

  static const _steps = [
    DeliveryStatus.pending,
    DeliveryStatus.accepted,
    DeliveryStatus.pickedUp,
    DeliveryStatus.inTransit,
    DeliveryStatus.delivered,
  ];

  @override
  Widget build(BuildContext context) {
    final activeIndex = _steps.indexOf(status).clamp(0, _steps.length - 1);
    return Row(
      children: [
        for (var i = 0; i < _steps.length; i++) ...[
          Container(
            width: 12,
            height: 12,
            decoration: BoxDecoration(
              color: i <= activeIndex ? SomaColors.primary : SomaColors.border,
              shape: BoxShape.circle,
            ),
          ),
          if (i != _steps.length - 1)
            Expanded(
              child: Container(
                height: 3,
                color: i < activeIndex ? SomaColors.primary : SomaColors.border,
              ),
            ),
        ],
      ],
    );
  }
}

class _Loading extends StatelessWidget {
  const _Loading();

  @override
  Widget build(BuildContext context) => const Scaffold(
    body: Center(child: CircularProgressIndicator(color: SomaColors.primary)),
  );
}

class _ErrorView extends StatelessWidget {
  const _ErrorView({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Text(message, style: SomaText.body, textAlign: TextAlign.center),
      ),
    ),
  );
}
