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
import 'rider_controller.dart';

/// The rider's active job: map + the single next action that advances the
/// lifecycle. A trip can carry several packages — once picked up, "Deliver"
/// hands off one item at a time (in stop order) until the trip auto-completes.
/// Each heartbeat from [RiderController] streams the rider's position to the
/// sender's tracking map.
class RiderJobScreen extends ConsumerStatefulWidget {
  const RiderJobScreen({super.key, required this.delivery});

  final Delivery delivery;

  @override
  ConsumerState<RiderJobScreen> createState() => _RiderJobScreenState();
}

class _RiderJobScreenState extends ConsumerState<RiderJobScreen> {
  late Delivery _delivery = widget.delivery;
  bool _busy = false;

  /// The item still awaiting hand-off that's next in stop order, or null once
  /// everything on the trip has been delivered.
  Package? get _activePackage {
    final pending = _delivery.packages.where((p) => p.status != PackageStatus.delivered).toList()
      ..sort((a, b) => a.sequence.compareTo(b.sequence));
    return pending.isEmpty ? null : pending.first;
  }

  String get _actionLabel {
    if (_delivery.status == DeliveryStatus.accepted) return 'Confirm pickup';
    final active = _activePackage;
    if (active == null) return 'Done';
    return _delivery.isMultiPackage ? 'Deliver to ${active.recipientName}' : 'Complete delivery';
  }

  ({String title, String subtitle}) get _copy {
    if (_delivery.status == DeliveryStatus.accepted) {
      return (title: 'Head to pickup', subtitle: _delivery.pickupAddress);
    }
    final active = _activePackage;
    if (active == null) return (title: 'Delivered', subtitle: 'Nice work — job complete.');
    return (
      title: _delivery.isMultiPackage ? 'Deliver the next item' : 'Deliver the package',
      subtitle: active.dropoffAddress,
    );
  }

  Future<void> _advance() async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      final Delivery updated;
      if (_delivery.status == DeliveryStatus.accepted) {
        updated = await ref
            .read(riderApiProvider)
            .advance(_delivery.id, DeliveryStatus.pickedUp);
      } else {
        final active = _activePackage;
        if (active == null) return;
        updated = await ref.read(riderApiProvider).deliverPackage(_delivery.id, active.id);
      }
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
    final active = _activePackage;

    return Scaffold(
      body: Stack(
        children: [
          Positioned.fill(
            child: SomaMap(
              pickup: LatLng(_delivery.pickupLat, _delivery.pickupLng),
              dropoff: active != null
                  ? LatLng(active.dropoffLat, active.dropoffLng)
                  : LatLng(_delivery.pickupLat, _delivery.pickupLng),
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
          for (final package in delivery.packages) ...[
            _PackageFactRow(package: package),
            const Divider(height: 20, color: SomaColors.border),
          ],
          Row(
            children: [
              Text('You earn', style: SomaText.label),
              const Spacer(),
              Text(
                delivery.paymentMethod == PaymentMethod.cash ? 'Cash · ' : '',
                style: SomaText.small,
              ),
              Text(money(delivery.fare.totalFare), style: SomaText.titleM),
            ],
          ),
        ],
      ),
    );
  }
}

class _PackageFactRow extends StatelessWidget {
  const _PackageFactRow({required this.package});

  final Package package;

  @override
  Widget build(BuildContext context) {
    final delivered = package.status == PackageStatus.delivered;
    return Row(
      children: [
        Icon(
          delivered ? Icons.check_circle : Icons.person_outline,
          size: 18,
          color: delivered ? SomaColors.primary : SomaColors.textSecondary,
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            package.recipientName,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: SomaText.label,
          ),
        ),
        Text(
          delivered ? 'Delivered' : package.progressLabel,
          style: SomaText.small.copyWith(
            color: delivered ? SomaColors.primary : SomaColors.textSecondary,
            fontWeight: FontWeight.w700,
          ),
        ),
      ],
    );
  }
}
