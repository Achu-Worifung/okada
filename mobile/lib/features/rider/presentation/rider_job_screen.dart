import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_map.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../../tracking/presentation/tracking_controller.dart';
import 'navigation_controller.dart';
import 'rider_controller.dart';

/// The rider's active job: map + the single next action that advances the
/// lifecycle (confirm pickup → start delivery → complete). Each heartbeat from
/// [RiderController] streams the rider's position to the sender's tracking map.
class RiderJobScreen extends ConsumerStatefulWidget {
  const RiderJobScreen({super.key, required this.delivery});

  final Delivery delivery;

  @override
  ConsumerState<RiderJobScreen> createState() => _RiderJobScreenState();
}

class _RiderJobScreenState extends ConsumerState<RiderJobScreen> {
  late Delivery _delivery = widget.delivery;
  bool _busy = false;
  bool _handledCancel = false;

  /// Where the rider is navigating right now: the pickup while heading there,
  /// the dropoff once the package is aboard, and nowhere once delivered. This
  /// is the target the live route (and any wrong-turn reroute) aims at.
  NavTarget? get _navTarget => switch (_delivery.status) {
        DeliveryStatus.accepted =>
          (lat: _delivery.pickupLat, lng: _delivery.pickupLng),
        DeliveryStatus.pickedUp || DeliveryStatus.inTransit =>
          (lat: _delivery.dropoffLat, lng: _delivery.dropoffLng),
        _ => null,
      };

  DeliveryStatus? get _next => switch (_delivery.status) {
        DeliveryStatus.accepted => DeliveryStatus.pickedUp,
        DeliveryStatus.pickedUp => DeliveryStatus.inTransit,
        DeliveryStatus.inTransit => DeliveryStatus.delivered,
        _ => null,
      };

  String get _actionLabel => switch (_delivery.status) {
        DeliveryStatus.accepted => 'Confirm pickup',
        DeliveryStatus.pickedUp => 'Start delivery',
        DeliveryStatus.inTransit => 'Complete delivery',
        _ => 'Done',
      };

  ({String title, String subtitle}) get _copy => switch (_delivery.status) {
        DeliveryStatus.accepted => (
          title: 'Head to pickup',
          subtitle: _delivery.pickupAddress,
        ),
        DeliveryStatus.pickedUp => (
          title: 'Deliver the package',
          subtitle: _delivery.dropoffAddress,
        ),
        DeliveryStatus.inTransit => (
          title: 'On the way',
          subtitle: 'To ${_delivery.recipientName}',
        ),
        _ => (title: 'Delivered', subtitle: 'Nice work — job complete.'),
      };

  Future<void> _advance() async {
    final next = _next;
    if (next == null || _busy) return;
    setState(() => _busy = true);
    try {
      final updated = await ref.read(riderApiProvider).advance(_delivery.id, next);
      if (mounted) setState(() => _delivery = updated);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(asApiException(error).message)),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final delivered = _delivery.status == DeliveryStatus.delivered;
    final copy = _copy;

    // A sender can cancel while the rider is still en route. The cancellation is
    // broadcast on the delivery's tracking channel, so watch it and bail out of
    // the job (back to rider home) the moment it lands — the rider isn't left
    // driving to a pickup that's been called off.
    ref.listen(trackingStatusProvider(_delivery.id), (_, next) {
      final status = next.maybeWhen(data: (s) => s.status, orElse: () => null);
      if (status == DeliveryStatus.cancelled && !_handledCancel && mounted) {
        _handledCancel = true;
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('The sender cancelled this delivery.')),
        );
        context.go('/rider');
      }
    });

    // Live navigation to the active target. It streams the rider's GPS and, on
    // a wrong turn, recomputes the route from where they now are — surfaced here
    // as a fresh polyline plus a nudge so the rider knows the line changed.
    final target = _navTarget;
    NavRoute? nav;
    if (target != null) {
      ref.listen(navigationProvider(target), (prev, next) {
        final was = prev?.maybeWhen(data: (v) => v.reroutes, orElse: () => 0) ?? 0;
        final now = next.maybeWhen(data: (v) => v.reroutes, orElse: () => 0);
        if (now > was && mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Wrong turn — route recalculated.')),
          );
        }
      });
      nav = ref
          .watch(navigationProvider(target))
          .maybeWhen(data: (v) => v, orElse: () => null);
    }

    return Scaffold(
      body: Stack(
        children: [
          Positioned.fill(
            child: SomaMap(
              pickup: LatLng(_delivery.pickupLat, _delivery.pickupLng),
              dropoff: LatLng(_delivery.dropoffLat, _delivery.dropoffLng),
              route: nav?.polyline,
              riderLocation: nav?.position,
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
                  padding: const EdgeInsets.fromLTRB(22, 16, 22, 18),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Container(
                            width: 46,
                            height: 46,
                            decoration: BoxDecoration(
                              color: delivered
                                  ? SomaColors.primary
                                  : SomaColors.primaryTint,
                              borderRadius: BorderRadius.circular(13),
                            ),
                            child: Icon(
                              delivered ? Icons.check_rounded : Icons.two_wheeler,
                              color: delivered ? Colors.white : SomaColors.primary,
                            ),
                          ),
                          const SizedBox(width: 14),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(copy.title, style: SomaText.h3),
                                const SizedBox(height: 2),
                                Text(
                                  copy.subtitle,
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: SomaText.caption,
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 16),
                      _JobFacts(delivery: _delivery),
                      const SizedBox(height: 16),
                      if (delivered)
                        PrimaryButton(
                          label: 'Finish',
                          onPressed: () => context.go('/rider'),
                        )
                      else
                        PrimaryButton(
                          label: _actionLabel,
                          busy: _busy,
                          onPressed: _advance,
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

/// Opens the active-job screen from just a delivery id — the entry point when
/// the app is relaunched mid-job (a push tap, or a cold start) and doesn't have
/// the [Delivery] object in hand. Fetches it via the rider-scoped endpoint;
/// falls back to rider home if the job can't be loaded (finished, reassigned).
class RiderJobLoader extends ConsumerWidget {
  const RiderJobLoader({super.key, required this.deliveryId});

  final String deliveryId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return ref.watch(riderDeliveryProvider(deliveryId)).when(
          data: (delivery) => RiderJobScreen(delivery: delivery),
          loading: () => const Scaffold(
            body: Center(
              child: CircularProgressIndicator(color: SomaColors.primary),
            ),
          ),
          error: (_, __) => _RiderJobUnavailable(
            onBack: () => context.go('/rider'),
          ),
        );
  }
}

class _RiderJobUnavailable extends StatelessWidget {
  const _RiderJobUnavailable({required this.onBack});

  final VoidCallback onBack;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: Padding(
            padding: const EdgeInsets.all(28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(
                  Icons.inbox_outlined,
                  size: 40,
                  color: SomaColors.textSecondary,
                ),
                const SizedBox(height: 14),
                Text(
                  "This job isn't available",
                  style: SomaText.h3,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 6),
                Text(
                  'It may have finished or been reassigned.',
                  style: SomaText.caption,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 20),
                SizedBox(
                  width: 200,
                  child: PrimaryButton(label: 'Back to home', onPressed: onBack),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _JobFacts extends StatelessWidget {
  const _JobFacts({required this.delivery});

  final Delivery delivery;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: SomaColors.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Column(
        children: [
          Row(
            children: [
              const Icon(Icons.person_outline, size: 18, color: SomaColors.textSecondary),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  delivery.recipientName,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: SomaText.label,
                ),
              ),
              Text(
                delivery.paymentMethod == PaymentMethod.cash
                    ? 'Cash on delivery'
                    : 'Paid',
                style: SomaText.small,
              ),
            ],
          ),
          const Divider(height: 20, color: SomaColors.border),
          Row(
            children: [
              Text('You earn', style: SomaText.label),
              const Spacer(),
              Text(money(delivery.fare.totalFare), style: SomaText.titleM),
            ],
          ),
        ],
      ),
    );
  }
}
