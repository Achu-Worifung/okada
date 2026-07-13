import 'dart:async';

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

class _RiderOfferSheetState extends State<RiderOfferSheet> {
  late int _remaining = widget.offer.expiresInS;
  Timer? _ticker;

  @override
  void initState() {
    super.initState();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (!mounted) return;
      if (_remaining <= 1) {
        _ticker?.cancel();
        Navigator.of(context).maybePop(); // times out → null
      } else {
        setState(() => _remaining--);
      }
    });
  }

  @override
  void dispose() {
    _ticker?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final offer = widget.offer;
    final progress = (_remaining / offer.expiresInS).clamp(0.0, 1.0);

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
              Row(
                children: [
                  Expanded(
                    child: Text(
                      offer.isMultiStop
                          ? '${offer.stops.length}-item delivery request'
                          : 'New delivery request',
                      style: SomaText.h3,
                    ),
                  ),
                  Text('${_remaining}s', style: SomaText.h3.copyWith(color: SomaColors.primary)),
                ],
              ),
              const SizedBox(height: 10),
              ClipRRect(
                borderRadius: BorderRadius.circular(3),
                child: LinearProgressIndicator(
                  value: progress,
                  minHeight: 5,
                  backgroundColor: SomaColors.border,
                  valueColor: const AlwaysStoppedAnimation(SomaColors.primary),
                ),
              ),
              const SizedBox(height: 18),
              _Leg(
                icon: Icons.trip_origin,
                color: SomaColors.primary,
                label: 'Pickup',
                address: offer.pickupAddress,
                detail: '${offer.riderDistanceKm.toStringAsFixed(1)} km away',
              ),
              for (var i = 0; i < offer.stops.length; i++) ...[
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
                  label: offer.isMultiStop ? 'Stop ${i + 1}' : 'Drop-off',
                  address: offer.stops[i].address,
                  detail: i == offer.stops.length - 1
                      ? '${offer.distanceKm.toStringAsFixed(1)} km trip'
                      : '',
                ),
              ],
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
