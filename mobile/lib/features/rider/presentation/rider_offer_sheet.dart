import 'package:flutter/material.dart';

import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../domain/rider_offer.dart';

/// Modal shown when a job offer arrives. Pops `true` (accept), `false` (decline),
/// or `null` (the offer window elapsed and it auto-dismissed).
class RiderOfferSheet extends StatefulWidget {
  const RiderOfferSheet({super.key, required this.offer});

  final RiderOffer offer;

  @override
  State<RiderOfferSheet> createState() => _RiderOfferSheetState();
}

class _RiderOfferSheetState extends State<RiderOfferSheet>
    with SingleTickerProviderStateMixin {
  /// Drives the countdown continuously (per-frame) instead of in one-second
  /// jumps, so the shrinking bar animates smoothly. Remaining time is read as
  /// `1 - value`; the integer seconds label is derived from the same source.
  late final AnimationController _controller;

  int get _total => widget.offer.expiresInS;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: Duration(seconds: _total),
    )..addStatusListener((status) {
        // Window elapsed → auto-dismiss with null so dispatch moves on.
        if (status == AnimationStatus.completed && mounted) {
          Navigator.of(context).maybePop();
        }
      });
    _controller.forward();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final offer = widget.offer;

    return Container(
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
              AnimatedBuilder(
                animation: _controller,
                builder: (context, _) {
                  final remaining = (1 - _controller.value).clamp(0.0, 1.0);
                  final secondsLeft = (remaining * _total).ceil().clamp(0, _total);
                  return Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: Text('New delivery request', style: SomaText.h3),
                          ),
                          Text(
                            '${secondsLeft}s',
                            style: SomaText.h3.copyWith(color: SomaColors.primary),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      ClipRRect(
                        borderRadius: BorderRadius.circular(3),
                        child: LinearProgressIndicator(
                          value: remaining,
                          minHeight: 5,
                          backgroundColor: SomaColors.border,
                          valueColor: const AlwaysStoppedAnimation(SomaColors.primary),
                        ),
                      ),
                    ],
                  );
                },
              ),
              const SizedBox(height: 18),
              _Leg(
                icon: Icons.trip_origin,
                color: SomaColors.primary,
                label: 'Pickup',
                address: offer.pickupAddress,
                detail: '${offer.riderDistanceKm.toStringAsFixed(1)} km away',
              ),
              const Padding(
                padding: EdgeInsets.only(left: 11),
                child: SizedBox(
                  height: 22,
                  child: VerticalDivider(width: 2, thickness: 2, color: SomaColors.border),
                ),
              ),
              _Leg(
                icon: Icons.place,
                color: SomaColors.danger,
                label: 'Drop-off',
                address: offer.dropoffAddress,
                detail: '${offer.distanceKm.toStringAsFixed(1)} km trip',
              ),
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: SomaColors.bgSofter,
                  borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                ),
                child: Row(
                  children: [
                    Text('You earn', style: SomaText.label),
                    const Spacer(),
                    Text(money(offer.totalFare), style: SomaText.titleM),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              PrimaryButton(
                label: 'Accept',
                onPressed: () => Navigator.of(context).pop(true),
              ),
              const SizedBox(height: 4),
              Center(
                child: TextButton(
                  onPressed: () => Navigator.of(context).pop(false),
                  child: Text(
                    'Decline',
                    style: SomaText.label.copyWith(
                      color: SomaColors.textSecondary,
                      fontWeight: FontWeight.w700,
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

class _Leg extends StatelessWidget {
  const _Leg({
    required this.icon,
    required this.color,
    required this.label,
    required this.address,
    required this.detail,
  });

  final IconData icon;
  final Color color;
  final String label;
  final String address;
  final String detail;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 22, color: color),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: SomaText.small),
              Text(
                address,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: SomaText.label,
              ),
            ],
          ),
        ),
        const SizedBox(width: 8),
        Text(detail, style: SomaText.small),
      ],
    );
  }
}
