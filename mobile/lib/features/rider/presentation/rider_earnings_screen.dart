import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import 'rider_controller.dart';

/// The rider's lifetime earnings summary and completed-job history.
class RiderEarningsScreen extends ConsumerWidget {
  const RiderEarningsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final earnings = ref.watch(riderEarningsProvider);
    final history = ref.watch(riderHistoryProvider);

    return Scaffold(
      appBar: AppBar(
        backgroundColor: SomaColors.surface,
        elevation: 0,
        leading: IconButton(
          icon: const Icon(Icons.arrow_back, color: SomaColors.ink),
          onPressed: () => context.pop(),
        ),
        title: Text('Earnings', style: SomaText.h3),
      ),
      backgroundColor: SomaColors.surface,
      body: SafeArea(
        child: RefreshIndicator(
          color: SomaColors.primary,
          onRefresh: () async {
            ref.invalidate(riderEarningsProvider);
            ref.invalidate(riderHistoryProvider);
            await ref.read(riderHistoryProvider.future);
          },
          child: ListView(
            padding: const EdgeInsets.fromLTRB(22, 8, 22, 24),
            children: [
              earnings.when(
                loading: () => const _SummaryCard(completed: null, totalEarned: null),
                error: (e, _) => _SummaryError(message: asApiException(e).message),
                data: (value) => _SummaryCard(
                  completed: value.completedDeliveries,
                  totalEarned: value.totalEarned,
                ),
              ),
              const SizedBox(height: 22),
              Text('Completed deliveries', style: SomaText.labelBold),
              const SizedBox(height: 10),
              history.when(
                loading: () => const _HistorySkeleton(),
                error: (e, _) => _HistoryError(message: asApiException(e).message),
                data: (deliveries) => deliveries.isEmpty
                    ? const _HistoryEmpty()
                    : Column(
                        children: [
                          for (final d in deliveries) _HistoryTile(delivery: d),
                        ],
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _SummaryCard extends StatelessWidget {
  const _SummaryCard({required this.completed, required this.totalEarned});

  final int? completed;
  final double? totalEarned;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: SomaColors.primary,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Total earned',
            style: SomaText.caption.copyWith(color: Colors.white.withValues(alpha: 0.85)),
          ),
          const SizedBox(height: 6),
          Text(
            totalEarned == null ? '—' : money(totalEarned!),
            style: SomaText.h1.copyWith(color: Colors.white),
          ),
          const SizedBox(height: 4),
          Text(
            completed == null
                ? 'Loading…'
                : '$completed ${completed == 1 ? 'delivery' : 'deliveries'} completed',
            style: SomaText.caption.copyWith(color: Colors.white.withValues(alpha: 0.85)),
          ),
        ],
      ),
    );
  }
}

class _SummaryError extends StatelessWidget {
  const _SummaryError({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Container(
        width: double.infinity,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: SomaColors.dangerTint,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        ),
        child: Text(message, style: SomaText.small.copyWith(color: SomaColors.danger)),
      );
}

class _HistoryTile extends StatelessWidget {
  const _HistoryTile({required this.delivery});

  final Delivery delivery;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: SomaColors.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        ),
        child: Row(
          children: [
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: SomaColors.primaryTint,
                borderRadius: BorderRadius.circular(11),
              ),
              child: const Icon(Icons.check_rounded, color: SomaColors.primary, size: 20),
            ),
            const SizedBox(width: 12),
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
                  const SizedBox(height: 2),
                  Text(_formatWhen(delivery.createdAt), style: SomaText.caption),
                ],
              ),
            ),
            Text(money(delivery.fare.totalFare), style: SomaText.titleM),
          ],
        ),
      ),
    );
  }
}

class _HistorySkeleton extends StatelessWidget {
  const _HistorySkeleton();

  @override
  Widget build(BuildContext context) => Column(
        children: List.generate(
          3,
          (_) => Container(
            margin: const EdgeInsets.only(bottom: 10),
            height: 68,
            decoration: BoxDecoration(
              color: SomaColors.bgSofter,
              borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
            ),
          ),
        ),
      );
}

class _HistoryError extends StatelessWidget {
  const _HistoryError({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) =>
      Text(message, style: SomaText.small.copyWith(color: SomaColors.danger));
}

class _HistoryEmpty extends StatelessWidget {
  const _HistoryEmpty();

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 24),
        child: Center(
          child: Text(
            'Completed deliveries will show up here.',
            style: SomaText.caption,
            textAlign: TextAlign.center,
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
