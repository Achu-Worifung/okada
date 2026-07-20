import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../domain/rider_earnings.dart';
import 'rider_controller.dart';

/// The rider's earnings: a summary of what they've made and how they're rated,
/// over the list of jobs they've completed.
class RiderEarningsScreen extends ConsumerWidget {
  const RiderEarningsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final earnings = ref.watch(riderEarningsProvider);

    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 6, 22, 8),
              child: Row(
                children: [
                  const SomaBackButton(),
                  const SizedBox(width: 14),
                  Text('Earnings', style: SomaText.h3),
                ],
              ),
            ),
            Expanded(
              child: earnings.when(
                loading: () => const Center(
                  child: CircularProgressIndicator(color: SomaColors.primary),
                ),
                error: (e, _) => _ErrorState(
                  message: asApiException(e).message,
                  onRetry: () => ref.invalidate(riderEarningsProvider),
                ),
                data: (data) => RefreshIndicator(
                  color: SomaColors.primary,
                  onRefresh: () => ref.refresh(riderEarningsProvider.future),
                  child: ListView(
                    padding: const EdgeInsets.fromLTRB(22, 8, 22, 24),
                    children: [
                      _SummaryCard(earnings: data),
                      const SizedBox(height: 22),
                      Text('Completed jobs', style: SomaText.labelBold),
                      const SizedBox(height: 12),
                      if (data.deliveries.isEmpty)
                        const _EmptyHistory()
                      else
                        for (final d in data.deliveries) _HistoryTile(delivery: d),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SummaryCard extends StatelessWidget {
  const _SummaryCard({required this.earnings});

  final RiderEarnings earnings;

  @override
  Widget build(BuildContext context) {
    final rating = earnings.averageRating;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: SomaColors.primaryTint,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        border: Border.all(color: SomaColors.primaryTintBorder, width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Total earned', style: SomaText.caption),
          const SizedBox(height: 4),
          Text(
            money(earnings.totalEarned),
            style: SomaText.display.copyWith(color: SomaColors.primary),
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              Expanded(
                child: _Stat(
                  label: 'Deliveries',
                  value: '${earnings.deliveriesCompleted}',
                ),
              ),
              Container(width: 1, height: 34, color: SomaColors.primaryTintBorder),
              Expanded(
                child: _Stat(
                  label: rating == null
                      ? 'No ratings yet'
                      : 'Rating (${earnings.ratingCount})',
                  value: rating == null ? '—' : rating.toStringAsFixed(1),
                  icon: rating == null ? null : Icons.star_rounded,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat({required this.label, required this.value, this.icon});

  final String label;
  final String value;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            if (icon != null) ...[
              Icon(icon, size: 18, color: SomaColors.primary),
              const SizedBox(width: 4),
            ],
            Text(value, style: SomaText.h2),
          ],
        ),
        const SizedBox(height: 2),
        Text(label, style: SomaText.small, textAlign: TextAlign.center),
      ],
    );
  }
}

class _HistoryTile extends StatelessWidget {
  const _HistoryTile({required this.delivery});

  final Delivery delivery;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: SomaColors.surface,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
          border: Border.all(color: SomaColors.border, width: 1.5),
        ),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    delivery.dropoffAddress,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: SomaText.label,
                  ),
                  const SizedBox(height: 3),
                  Text(_formatWhen(delivery.createdAt), style: SomaText.caption),
                ],
              ),
            ),
            const SizedBox(width: 12),
            Text(money(delivery.fare.totalFare), style: SomaText.titleM),
          ],
        ),
      ),
    );
  }
}

class _EmptyHistory extends StatelessWidget {
  const _EmptyHistory();

  @override
  Widget build(BuildContext context) => Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(vertical: 32, horizontal: 20),
        decoration: BoxDecoration(
          color: SomaColors.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        ),
        child: Column(
          children: [
            const Icon(
              Icons.two_wheeler,
              size: 34,
              color: SomaColors.textSecondary,
            ),
            const SizedBox(height: 12),
            Text(
              'No completed jobs yet',
              style: SomaText.label,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 4),
            Text(
              'Go online and accept your first delivery to start earning.',
              style: SomaText.caption,
              textAlign: TextAlign.center,
            ),
          ],
        ),
      );
}

class _ErrorState extends StatelessWidget {
  const _ErrorState({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(
                Icons.wifi_off_rounded,
                color: SomaColors.textSecondary,
                size: 28,
              ),
              const SizedBox(height: 14),
              Text(
                "Couldn't load your earnings",
                style: SomaText.h3,
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 8),
              Text(message, style: SomaText.body, textAlign: TextAlign.center),
              const SizedBox(height: 20),
              SizedBox(
                width: 180,
                child: PrimaryButton(label: 'Try again', onPressed: onRetry),
              ),
            ],
          ),
        ),
      );
}

String _formatWhen(DateTime? dt) {
  if (dt == null) return '';
  final local = dt.toLocal();
  final now = DateTime.now();
  final startOfToday = DateTime(now.year, now.month, now.day);
  final startOfThat = DateTime(local.year, local.month, local.day);
  final days = startOfToday.difference(startOfThat).inDays;
  final time = DateFormat('h:mm a').format(local);
  if (days == 0) return 'Today, $time';
  if (days == 1) return 'Yesterday, $time';
  if (days < 7) return '${DateFormat('EEE').format(local)}, $time';
  if (local.year == now.year) return DateFormat('d MMM').format(local);
  return DateFormat('d MMM yyyy').format(local);
}
