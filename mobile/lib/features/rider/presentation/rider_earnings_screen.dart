import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../data/rider_api.dart';
import 'rider_controller.dart';
import 'withdraw_sheet.dart';
import '../../../core/theme/palette.dart';

/// The rider's lifetime earnings summary and completed-job history.
class RiderEarningsScreen extends ConsumerWidget {
  const RiderEarningsScreen({super.key});

  Future<void> _openWithdraw(
    BuildContext context, WidgetRef ref, double available,
  ) async {
    final withdrawn = await showWithdrawSheet(context, available: available);
    if (withdrawn == true) {
      ref.invalidate(riderEarningsProvider);
      ref.invalidate(riderPayoutsProvider);
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final earnings = ref.watch(riderEarningsProvider);
    final history = ref.watch(riderHistoryProvider);
    final payouts = ref.watch(riderPayoutsProvider);

    return Scaffold(
      appBar: AppBar(
        backgroundColor: context.soma.surface,
        elevation: 0,
        leading: IconButton(
          icon: Icon(Icons.arrow_back, color: context.soma.ink),
          onPressed: () => context.pop(),
        ),
        title: Text('Earnings', style: context.text.h3),
      ),
      backgroundColor: context.soma.surface,
      body: SafeArea(
        child: RefreshIndicator(
          color: context.soma.primary,
          onRefresh: () async {
            ref.invalidate(riderEarningsProvider);
            ref.invalidate(riderHistoryProvider);
            ref.invalidate(riderPayoutsProvider);
            await ref.read(riderHistoryProvider.future);
          },
          child: ListView(
            padding: const EdgeInsets.fromLTRB(22, 8, 22, 24),
            children: [
              earnings.when(
                loading: () => const _SummaryCard(earnings: null),
                error: (e, _) => _SummaryError(message: asApiException(e).message),
                data: (value) => _SummaryCard(
                  earnings: value,
                  onWithdraw: value.availableBalance > 0
                      ? () => _openWithdraw(context, ref, value.availableBalance)
                      : null,
                ),
              ),
              const SizedBox(height: 22),
              payouts.maybeWhen(
                data: (list) => list.isEmpty
                    ? const SizedBox.shrink()
                    : Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('Withdrawals', style: context.text.labelBold),
                          const SizedBox(height: 10),
                          for (final p in list) _PayoutTile(payout: p),
                          const SizedBox(height: 12),
                        ],
                      ),
                orElse: () => const SizedBox.shrink(),
              ),
              Text('Completed deliveries', style: context.text.labelBold),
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
  const _SummaryCard({required this.earnings, this.onWithdraw});

  final RiderEarnings? earnings;
  final VoidCallback? onWithdraw;

  @override
  Widget build(BuildContext context) {
    final value = earnings;
    // The card is a primary fill, so its text is the on-primary colour rather
    // than the scheme's greys — a neutral grey over green washes out.
    final onFill = context.soma.onPrimary;
    final faded = onFill.withValues(alpha: 0.85);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: context.soma.primary,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Available balance', style: context.text.caption.copyWith(color: faded)),
          const SizedBox(height: 6),
          Text(
            value == null ? '—' : money(value.availableBalance),
            style: context.text.h1.copyWith(color: onFill),
          ),
          const SizedBox(height: 4),
          Text(
            value == null
                ? 'Loading…'
                : '${money(value.totalEarned)} earned · '
                    '${money(value.totalWithdrawn)} withdrawn · '
                    '${value.completedDeliveries} '
                    '${value.completedDeliveries == 1 ? 'delivery' : 'deliveries'}',
            style: context.text.caption.copyWith(color: faded),
          ),
          // Account for every cedi the rider earned but can't withdraw yet.
          // Without these the balance is simply lower than the arithmetic above
          // implies, and a rider who has just been paid for a delivery reads
          // that as the app losing their money.
          if (value != null && value.held > 0)
            _BalanceNote(
              icon: Icons.gpp_maybe_outlined,
              text: '${money(value.held)} on hold while a delivery is reviewed',
              color: onFill,
            ),
          if (value != null && value.pendingClearance > 0)
            _BalanceNote(
              icon: Icons.schedule_outlined,
              text: '${money(value.pendingClearance)} still clearing',
              color: onFill,
            ),
          const SizedBox(height: 14),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: onWithdraw,
              style: FilledButton.styleFrom(
                backgroundColor: onFill,
                disabledBackgroundColor: onFill.withValues(alpha: 0.4),
                foregroundColor: context.soma.primary,
                padding: const EdgeInsets.symmetric(vertical: 13),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                ),
              ),
              child: Text(
                'Withdraw',
                style: context.text.labelBold.copyWith(color: context.soma.primary),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// One line inside the summary card explaining why the available balance is
/// short of what was earned.
///
/// Sits above the Withdraw button rather than below it, so the rider reads the
/// reason before they reach for the money — the withdraw sheet refusing an
/// amount is a worse place to learn that some of it is frozen.
class _BalanceNote extends StatelessWidget {
  const _BalanceNote({
    required this.icon,
    required this.text,
    required this.color,
  });

  final IconData icon;
  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            // Optical alignment with the caption's cap height.
            padding: const EdgeInsets.only(top: 1, right: 6),
            child: Icon(icon, size: 15, color: color.withValues(alpha: 0.85)),
          ),
          Expanded(
            child: Text(
              text,
              style: context.text.caption.copyWith(color: color),
            ),
          ),
        ],
      ),
    );
  }
}

class _PayoutTile extends StatelessWidget {
  const _PayoutTile({required this.payout});

  final Payout payout;

  @override
  Widget build(BuildContext context) {
    final (color, tint, label) = switch (payout.status) {
      'success' => (context.soma.primary, context.soma.primaryTint, 'Paid'),
      'failed' => (context.soma.danger, context.soma.dangerTint, 'Failed'),
      _ => (context.soma.textSlate, context.soma.surfaceRaised, 'Pending'),
    };
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: context.soma.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        ),
        child: Row(
          children: [
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: tint,
                borderRadius: BorderRadius.circular(11),
              ),
              child: Icon(Icons.arrow_outward_rounded, color: color, size: 20),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(money(payout.amount), style: context.text.label),
                  const SizedBox(height: 2),
                  Text(_formatWhen(payout.createdAt), style: context.text.caption),
                ],
              ),
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(
                color: tint,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Text(label, style: context.text.caption.copyWith(color: color)),
            ),
          ],
        ),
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
          color: context.soma.dangerTint,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        ),
        child: Text(message, style: context.text.small.copyWith(color: context.soma.danger)),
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
          color: context.soma.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        ),
        child: Row(
          children: [
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: context.soma.primaryTint,
                borderRadius: BorderRadius.circular(11),
              ),
              child: Icon(Icons.check_rounded, color: context.soma.primary, size: 20),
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
                    style: context.text.label,
                  ),
                  const SizedBox(height: 2),
                  Text(_formatWhen(delivery.createdAt), style: context.text.caption),
                ],
              ),
            ),
            Text(money(delivery.fare.totalFare), style: context.text.titleM),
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
              color: context.soma.bgSofter,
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
      Text(message, style: context.text.small.copyWith(color: context.soma.danger));
}

class _HistoryEmpty extends StatelessWidget {
  const _HistoryEmpty();

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 24),
        child: Center(
          child: Text(
            'Completed deliveries will show up here.',
            style: context.text.caption,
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
