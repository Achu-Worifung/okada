import 'package:clock/clock.dart';
import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart' show Ticker;

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../domain/rider_offer.dart';
import '../../../core/theme/palette.dart';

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
  /// Wall-clock instant the accept window closes. The countdown is derived from
  /// this rather than from counted frames, so it stays truthful across a
  /// background pause — a vsync-driven animation freezes while the app is hidden
  /// and then lies about the time left. The server hands us the *remaining*
  /// window on the replay path, so `expiresInS` is already the time we have.
  late final DateTime _deadline;

  /// Repaint clock: fires each frame so the bar glides rather than stepping once
  /// a second. It carries no time of its own — [_deadline] is the source truth.
  late final Ticker _ticker;

  /// Fraction of the window still remaining (1 → 0), recomputed every frame.
  final ValueNotifier<double> _remaining = ValueNotifier<double>(1);

  int get _total => widget.offer.expiresInS;

  @override
  void initState() {
    super.initState();
    _deadline = clock.now().add(Duration(seconds: _total));
    _ticker = createTicker(_onTick)..start();
  }

  void _onTick(Duration _) {
    final leftMs = _deadline.difference(clock.now()).inMilliseconds;
    if (leftMs <= 0) {
      _ticker.stop();
      // Window elapsed → auto-dismiss with null so dispatch moves on.
      if (mounted) Navigator.of(context).maybePop();
      return;
    }
    _remaining.value = (leftMs / (_total * 1000)).clamp(0.0, 1.0);
  }

  @override
  void dispose() {
    _ticker.dispose();
    _remaining.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final offer = widget.offer;

    return Container(
      decoration: BoxDecoration(
        color: context.soma.surface,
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
              ValueListenableBuilder<double>(
                valueListenable: _remaining,
                builder: (context, remaining, _) {
                  final secondsLeft = (remaining * _total).ceil().clamp(0, _total);
                  return Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: Text('New delivery request', style: context.text.h3),
                          ),
                          Text(
                            '${secondsLeft}s',
                            style: context.text.h3.copyWith(color: context.soma.primary),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      ClipRRect(
                        borderRadius: BorderRadius.circular(3),
                        child: LinearProgressIndicator(
                          value: remaining,
                          minHeight: 5,
                          backgroundColor: context.soma.border,
                          valueColor: AlwaysStoppedAnimation(context.soma.primary),
                        ),
                      ),
                    ],
                  );
                },
              ),
              const SizedBox(height: 18),
              _Leg(
                icon: Icons.trip_origin,
                color: context.soma.primary,
                label: 'Pickup',
                address: offer.pickupAddress,
                detail: '${offer.riderDistanceKm.toStringAsFixed(1)} km away',
              ),
              Padding(
                padding: EdgeInsets.only(left: 11),
                child: SizedBox(
                  height: 22,
                  child: VerticalDivider(width: 2, thickness: 2, color: context.soma.border),
                ),
              ),
              _Leg(
                icon: Icons.place,
                color: context.soma.danger,
                label: 'Drop-off',
                address: offer.dropoffAddress,
                detail: '${offer.distanceKm.toStringAsFixed(1)} km trip',
              ),
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: context.soma.bgSofter,
                  borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                ),
                child: Row(
                  children: [
                    Text('You earn', style: context.text.label),
                    const Spacer(),
                    Text(money(offer.totalFare), style: context.text.titleM),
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
                    style: context.text.label.copyWith(
                      color: context.soma.textSecondary,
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
              Text(label, style: context.text.small),
              Text(
                address,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: context.text.label,
              ),
            ],
          ),
        ),
        const SizedBox(width: 8),
        Text(detail, style: context.text.small),
      ],
    );
  }
}
