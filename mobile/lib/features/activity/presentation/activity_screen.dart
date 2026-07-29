import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_bottom_nav.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/booking_controller.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import 'activity_controller.dart';
import '../../../core/theme/palette.dart';

/// The Activity tab — the sender's deliveries, split into what's in progress
/// and what's done, each tappable through to live tracking.
class ActivityScreen extends ConsumerWidget {
  const ActivityScreen({super.key});

  static const _activeStatuses = {
    DeliveryStatus.pending,
    DeliveryStatus.accepted,
    DeliveryStatus.pickedUp,
    DeliveryStatus.inTransit,
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final deliveries = ref.watch(deliveriesListProvider);

    return Scaffold(
      bottomNavigationBar: SomaBottomNav(
        currentIndex: 1,
        onTap: (index) {
          if (index == 0) context.go('/home');
          if (index == 2) context.go('/account');
        },
      ),
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(26, 16, 26, 10),
              child: Text('Activity', style: SomaText.h1),
            ),
            Expanded(
              child: deliveries.when(
                loading: () => const _SkeletonList(),
                error: (e, _) => _ErrorState(
                  message: asApiException(e).message,
                  onRetry: () => ref.invalidate(deliveriesListProvider),
                ),
                data: (list) => list.isEmpty
                    ? _EmptyState(
                        onSend: () {
                          ref.read(bookingControllerProvider.notifier).reset();
                          context.push('/book/route');
                        },
                      )
                    : _DeliveryList(
                        deliveries: list,
                        onRefresh: () =>
                            ref.refresh(deliveriesListProvider.future),
                      ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _DeliveryList extends StatelessWidget {
  const _DeliveryList({required this.deliveries, required this.onRefresh});

  final List<Delivery> deliveries;
  final Future<void> Function() onRefresh;

  @override
  Widget build(BuildContext context) {
    // Booked-ahead deliveries waiting for their dispatch time get their own
    // group, split out from the live "in progress" ones (they're pending too).
    final upcoming = deliveries.where((d) => d.isUpcoming).toList()
      ..sort((a, b) => a.scheduledAt!.compareTo(b.scheduledAt!));
    final active = deliveries
        .where((d) =>
            !d.isUpcoming && ActivityScreen._activeStatuses.contains(d.status))
        .toList();
    final past = deliveries
        .where((d) =>
            !d.isUpcoming && !ActivityScreen._activeStatuses.contains(d.status))
        .toList();

    return RefreshIndicator(
      color: context.soma.primary,
      onRefresh: onRefresh,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(22, 4, 22, 24),
        children: [
          if (upcoming.isNotEmpty) ...[
            const _SectionLabel('Scheduled'),
            for (final d in upcoming) _DeliveryCard(delivery: d),
            const SizedBox(height: 18),
          ],
          if (active.isNotEmpty) ...[
            const _SectionLabel('In progress'),
            for (final d in active) _DeliveryCard(delivery: d),
            const SizedBox(height: 18),
          ],
          if (past.isNotEmpty) ...[
            const _SectionLabel('History'),
            for (final d in past) _DeliveryCard(delivery: d),
          ],
        ],
      ),
    );
  }
}

class _DeliveryCard extends StatelessWidget {
  const _DeliveryCard({required this.delivery});

  final Delivery delivery;

  @override
  Widget build(BuildContext context) {
    // A delivery still `pending` with a future `scheduledAt` hasn't been
    // dispatched yet — it's booked for later, not actively searching for a
    // rider right now, so it reads as "Scheduled" with its dispatch time
    // rather than the live "Finding rider" it would otherwise show.
    final upcoming = delivery.isUpcoming;
    final s = upcoming
        ? _StatusDisplay(
            'Scheduled',
            context.soma.primary,
            context.soma.primaryTint,
            Icons.schedule,
          )
        : _statusDisplay(context, delivery.status);
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        onTap: () => context.push('/track/${delivery.id}'),
        child: Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: context.soma.surface,
            borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
            border: Border.all(color: context.soma.border, width: 1.5),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Status and price lead the card — the two things you scan for.
              Row(
                children: [
                  _StatusPill(display: s),
                  const Spacer(),
                  Text(money(delivery.fare.totalFare), style: SomaText.titleM),
                ],
              ),
              const SizedBox(height: 14),
              // The route as labelled endpoints, matching the Confirm & Pay screen.
              _RouteLine(
                color: context.soma.primary,
                square: false,
                text: delivery.pickupAddress,
                strong: false,
              ),
              const SizedBox(height: 6),
              _RouteLine(
                color: context.soma.ink,
                square: true,
                text: delivery.dropoffAddress,
                strong: true,
              ),
              const SizedBox(height: 14),
              Divider(height: 1, color: context.soma.border),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      upcoming
                          ? 'To ${delivery.recipientName} · For ${_formatSchedule(delivery.scheduledAt)}'
                          : 'To ${delivery.recipientName} · ${_formatWhen(delivery.createdAt)}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: SomaText.caption,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Icon(
                    Icons.chevron_right,
                    color: context.soma.textMuted,
                    size: 20,
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _StatusPill extends StatelessWidget {
  const _StatusPill({required this.display});

  final _StatusDisplay display;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
      decoration: BoxDecoration(
        color: display.bg,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 7,
            height: 7,
            decoration: BoxDecoration(color: display.fg, shape: BoxShape.circle),
          ),
          const SizedBox(width: 6),
          Text(
            display.label,
            style: SomaText.small.copyWith(
              color: display.fg,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

/// One endpoint of a delivery's route — a coloured marker beside its address.
/// A round primary dot for pickup, a dark square for the drop-off, mirroring
/// the route summary on the Confirm & Pay screen.
class _RouteLine extends StatelessWidget {
  const _RouteLine({
    required this.color,
    required this.square,
    required this.text,
    required this.strong,
  });

  final Color color;
  final bool square;
  final String text;
  final bool strong;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: 3),
          child: Container(
            width: 9,
            height: 9,
            decoration: BoxDecoration(
              color: color,
              shape: square ? BoxShape.rectangle : BoxShape.circle,
              borderRadius: square ? BorderRadius.circular(2) : null,
            ),
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Text(
            text,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: strong
                ? SomaText.label
                : SomaText.caption.copyWith(color: context.soma.textSecondary),
          ),
        ),
      ],
    );
  }
}

class _SectionLabel extends StatelessWidget {
  const _SectionLabel(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(left: 4, top: 8, bottom: 8),
        child: Text(text, style: SomaText.caption),
      );
}

/// A friendly, teaching empty state — not a dead end.
class _EmptyState extends StatelessWidget {
  const _EmptyState({required this.onSend});

  final VoidCallback onSend;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 72,
                height: 72,
                decoration: BoxDecoration(
                  color: context.soma.primaryTint,
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  Icons.local_shipping_outlined,
                  color: context.soma.primary,
                  size: 32,
                ),
              ),
              const SizedBox(height: 18),
              Text(
                'No deliveries yet',
                style: SomaText.h2,
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 8),
              Text(
                'Your deliveries will show up here. Send your first package and '
                'track it door to door.',
                textAlign: TextAlign.center,
                style: SomaText.body,
              ),
              const SizedBox(height: 22),
              SizedBox(
                width: 220,
                child: PrimaryButton(
                  label: 'Send a package',
                  trailingArrow: true,
                  onPressed: onSend,
                ),
              ),
            ],
          ),
        ),
      );
}

/// Load failure (usually connectivity) with a plain message and a retry.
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
              Container(
                width: 64,
                height: 64,
                decoration: BoxDecoration(
                  color: context.soma.bgSoft,
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  Icons.wifi_off_rounded,
                  color: context.soma.textSecondary,
                  size: 28,
                ),
              ),
              const SizedBox(height: 16),
              Text(
                "Couldn't load your deliveries",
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

/// Skeleton placeholders while the list loads — content-shaped, per the
/// product convention of skeletons over a bare spinner.
class _SkeletonList extends StatelessWidget {
  const _SkeletonList();

  @override
  Widget build(BuildContext context) => ListView(
        padding: const EdgeInsets.fromLTRB(22, 12, 22, 24),
        physics: const NeverScrollableScrollPhysics(),
        children: List.generate(5, (_) => const _SkeletonCard()),
      );
}

class _SkeletonCard extends StatelessWidget {
  const _SkeletonCard();

  Widget _bar(BuildContext context, double width, double height) => Container(
        width: width,
        height: height,
        decoration: BoxDecoration(
          color: context.soma.bgSoft,
          borderRadius: BorderRadius.circular(6),
        ),
      );

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
            border: Border.all(color: context.soma.divider, width: 1.5),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  _bar(context, 88, 20),
                  const Spacer(),
                  _bar(context, 64, 16),
                ],
              ),
              const SizedBox(height: 16),
              _bar(context, 180, 12),
              const SizedBox(height: 10),
              _bar(context, 150, 12),
              const SizedBox(height: 16),
              _bar(context, 120, 11),
            ],
          ),
        ),
      );
}

// ----- status → visuals + copy -------------------------------------------

class _StatusDisplay {
  const _StatusDisplay(this.label, this.fg, this.bg, this.icon);

  final String label;
  final Color fg;
  final Color bg;
  final IconData icon;
}

_StatusDisplay _statusDisplay(BuildContext context, DeliveryStatus status) => switch (status) {
      DeliveryStatus.pending => _StatusDisplay(
          'Finding rider',
          context.soma.primary,
          context.soma.primaryTint,
          Icons.radar,
        ),
      DeliveryStatus.accepted => _StatusDisplay(
          'Rider assigned',
          context.soma.primary,
          context.soma.primaryTint,
          Icons.two_wheeler,
        ),
      DeliveryStatus.pickedUp => _StatusDisplay(
          'Picked up',
          context.soma.primary,
          context.soma.primaryTint,
          Icons.inventory_2_outlined,
        ),
      DeliveryStatus.inTransit => _StatusDisplay(
          'In transit',
          context.soma.primary,
          context.soma.primaryTint,
          Icons.local_shipping_outlined,
        ),
      DeliveryStatus.delivered => _StatusDisplay(
          'Delivered',
          context.soma.primary,
          context.soma.primaryTint,
          Icons.check_circle,
        ),
      DeliveryStatus.cancelled => _StatusDisplay(
          'Cancelled',
          context.soma.danger,
          context.soma.dangerTint,
          Icons.cancel_outlined,
        ),
      DeliveryStatus.expired => _StatusDisplay(
          'No rider found',
          context.soma.danger,
          context.soma.dangerTint,
          Icons.search_off,
        ),
    };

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

/// Forward-looking variant for a scheduled dispatch time (Today / Tomorrow / a
/// weekday / a date), always with the time of day.
String _formatSchedule(DateTime? dt) {
  if (dt == null) return '';
  final local = dt.toLocal();
  final now = DateTime.now();
  final startOfToday = DateTime(now.year, now.month, now.day);
  final startOfThat = DateTime(local.year, local.month, local.day);
  final days = startOfThat.difference(startOfToday).inDays; // positive = future
  final time = DateFormat('h:mm a').format(local);
  if (days == 0) return 'Today, $time';
  if (days == 1) return 'Tomorrow, $time';
  if (days > 1 && days < 7) return '${DateFormat('EEE').format(local)}, $time';
  if (local.year == now.year) return DateFormat('d MMM, h:mm a').format(local);
  return DateFormat('d MMM yyyy, h:mm a').format(local);
}
