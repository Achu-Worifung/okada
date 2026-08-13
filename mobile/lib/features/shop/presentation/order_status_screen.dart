import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/screen_header.dart';
import '../../../shared/widgets/status_timeline.dart';
import '../../../shared/utils/money.dart';
import '../domain/entities.dart';
import 'shop_controller.dart';
import 'widgets/write_review.dart';

/// Screen: a placed order's status, with a link into live delivery tracking
/// once a rider is carrying it.
class OrderStatusScreen extends ConsumerWidget {
  const OrderStatusScreen({
    super.key,
    required this.orderId,
    this.justPlaced = false,
  });

  final String orderId;

  /// Set by checkout on the push that follows a successful submit. The
  /// difference between arriving here from the pay button and arriving from
  /// the orders list is the whole reason this screen gets a success moment.
  final bool justPlaced;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final order = ref.watch(shopOrderProvider(orderId));

    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const ScreenHeader(title: 'Your order'),
            Expanded(
              child: order.when(
                loading: () => const Center(child: CircularProgressIndicator()),
                error: (e, _) => Center(
                  child: Padding(
                    padding: const EdgeInsets.all(32),
                    child: Text(asApiException(e).message,
                        style: context.text.body, textAlign: TextAlign.center),
                  ),
                ),
                data: (o) => RefreshIndicator(
                  onRefresh: () => ref.refresh(shopOrderProvider(orderId).future),
                  color: context.soma.primary,
                  child: ListView(
                    padding: const EdgeInsets.fromLTRB(22, 8, 22, 24),
                    children: [
                      _StatusPanel(status: o.status, justPlaced: justPlaced),
                      const SizedBox(height: 20),
                      Text(o.storeName, style: context.text.labelBold),
                      const SizedBox(height: 4),
                      Text(o.dropoffAddress, style: context.text.caption),
                      const SizedBox(height: 4),
                      Text(
                        'Ordered ${_orderedAt(o.createdAt)}',
                        style: context.text.caption,
                      ),
                      const SizedBox(height: 16),
                      Container(
                        padding: const EdgeInsets.all(16),
                        decoration: BoxDecoration(
                          color: context.soma.bgSofter,
                          borderRadius:
                              BorderRadius.circular(SomaSpacing.radiusCard),
                        ),
                        child: Column(
                          children: [
                            for (final line in o.items)
                              Padding(
                                padding:
                                    const EdgeInsets.symmetric(vertical: 6),
                                child: Row(
                                  children: [
                                    Expanded(
                                      // line.label, not line.name: an order of
                                      // two portions of the same dish is two
                                      // rows that would otherwise be identical
                                      // apart from the price.
                                      child: Text('${line.quantity}× ${line.label}',
                                          style: context.text.label),
                                    ),
                                    Text(money(line.lineTotal),
                                        style: context.text.label),
                                  ],
                                ),
                              ),
                            Divider(height: 18, color: context.soma.border),
                            _line(context, 'Items', money(o.itemSubtotal)),
                            _line(context, 'Delivery', money(o.deliveryFare)),
                            const SizedBox(height: 6),
                            Row(
                              children: [
                                // Expanded, not Spacer: at 200% font the label
                                // and the amount together are wider than a
                                // small phone, and a Spacer cannot give way.
                                Expanded(
                                  child: Text('Total',
                                      style: context.text.titleM),
                                ),
                                Text(money(o.total), style: context.text.titleM),
                              ],
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 20),
                      if (o.deliveryId != null)
                        PrimaryButton(
                          label: 'Track delivery',
                          trailingArrow: true,
                          onPressed: () =>
                              context.push('/track/${o.deliveryId}'),
                        )
                      else if (!o.status.isTerminal)
                        _CancelButton(orderId: o.id),
                      if (o.status == OrderStatus.delivered &&
                          o.storeId.isNotEmpty)
                        _RateStore(storeId: o.storeId),
                      const SizedBox(height: 24),
                      _GetHelp(order: o),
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

  Widget _line(BuildContext context, String label, String value) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(
          children: [
            Expanded(
              child: Text(label,
                  style: context.text.label
                      .copyWith(color: context.soma.textSecondary)),
            ),
            Text(value, style: context.text.label),
          ],
        ),
      );

  /// "today at 14:20" while the order is live, which is when most reading
  /// happens; older orders get the date so two orders from the same store
  /// stop being indistinguishable.
  String _orderedAt(DateTime createdAt) {
    final local = createdAt.toLocal();
    final now = DateTime.now();
    final sameDay = local.year == now.year &&
        local.month == now.month &&
        local.day == now.day;
    final time = DateFormat.Hm().format(local);
    if (sameDay) return 'today at $time';
    final yesterday = now.subtract(const Duration(days: 1));
    final wasYesterday = local.year == yesterday.year &&
        local.month == yesterday.month &&
        local.day == yesterday.day;
    if (wasYesterday) return 'yesterday at $time';
    return '${DateFormat.MMMd().format(local)} at $time';
  }
}

/// The invitation to rate, offered exactly once per delivered order.
///
/// Delivered isn't the whole condition: a customer who already reviewed this
/// order would tap through the sheet and be answered with a 409. The server
/// knows which of the two it is, so the button asks before it appears — and
/// once it's spent, the screen says so instead of leaving a hole where a
/// button used to be.
class _RateStore extends ConsumerWidget {
  const _RateStore({required this.storeId});

  final String storeId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final eligibility = ref
        .watch(reviewEligibilityProvider(storeId))
        .maybeWhen(data: (e) => e, orElse: () => ReviewEligibility.unknown);

    if (eligibility.reason == 'already_reviewed') {
      return Padding(
        padding: const EdgeInsets.only(top: 12),
        child: Row(
          children: [
            Icon(Icons.star_rounded, size: 18, color: context.soma.primary),
            const SizedBox(width: 8),
            Expanded(
              child: Text('Thanks — you rated this store.',
                  style: context.text.caption),
            ),
          ],
        ),
      );
    }
    if (!eligibility.canReview) return const SizedBox.shrink();

    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: OutlinedButton.icon(
        onPressed: () => writeReview(context, ref, storeId),
        style: OutlinedButton.styleFrom(
          minimumSize: const Size.fromHeight(52),
          side: BorderSide(color: context.soma.primary, width: 1.5),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
          ),
        ),
        icon: Icon(Icons.star_rounded, color: context.soma.primary),
        label: Text('Rate this store',
            style: context.text.button.copyWith(color: context.soma.primary)),
      ),
    );
  }
}

/// Contextual help for an order. Before a rider is carrying it, the useful
/// action is reaching support; once a delivery exists, a problem is best raised
/// against that delivery (the existing report flow), so we route there.
class _GetHelp extends StatelessWidget {
  const _GetHelp({required this.order});

  final ShopOrder order;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        border: Border.all(color: context.soma.border, width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Need help with this order?', style: context.text.labelBold),
          const SizedBox(height: 4),
          Text(
            order.deliveryId != null
                ? 'Something wrong with the delivery? Report it and our team will look into it.'
                : "We're here if something isn't right with your order.",
            style: context.text.caption,
          ),
          const SizedBox(height: 12),
          if (order.deliveryId != null)
            _HelpTile(
              icon: Icons.report_problem_outlined,
              label: 'Report a problem with the delivery',
              onTap: () => context.push('/report/${order.deliveryId}'),
            ),
          _HelpTile(
            icon: Icons.support_agent_outlined,
            label: 'Contact support',
            onTap: () => context.push('/account/help'),
          ),
        ],
      ),
    );
  }
}

class _HelpTile extends StatelessWidget {
  const _HelpTile({
    required this.icon,
    required this.label,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Row(
          children: [
            Icon(icon, size: 20, color: context.soma.primary),
            const SizedBox(width: 12),
            Expanded(child: Text(label, style: context.text.label)),
            Icon(Icons.chevron_right, color: context.soma.textMuted, size: 20),
          ],
        ),
      ),
    );
  }
}

/// The timeline, the state, and what it means — the hero of the screen.
class _StatusPanel extends StatelessWidget {
  const _StatusPanel({required this.status, this.justPlaced = false});

  final OrderStatus status;

  /// Whether this is the arrival straight off the pay button. Only then is the
  /// check drawn — see [_PlacedCheck].
  final bool justPlaced;

  @override
  Widget build(BuildContext context) {
    final soma = context.soma;
    final cancelled = status == OrderStatus.cancelled;
    final step = status.timelineIndex;

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(18, 18, 18, 20),
      decoration: BoxDecoration(
        color: cancelled ? soma.dangerTint : soma.primaryTint,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(
                cancelled
                    ? Icons.cancel_outlined
                    : (status == OrderStatus.delivered
                        ? Icons.check_circle_outline
                        : Icons.local_shipping_outlined),
                color: cancelled ? soma.danger : soma.primary,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  status.label,
                  style: context.text.titleM.copyWith(
                    color: cancelled ? soma.danger : soma.ink,
                  ),
                ),
              ),
              if (justPlaced && !cancelled) const _PlacedCheck(),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            status.detail,
            // On a tint, text is a darker shade of the tint's own hue, never
            // a neutral grey over colour.
            style: context.text.caption.copyWith(
              color: cancelled ? soma.danger : soma.primaryTextOnTint,
            ),
          ),
          if (step != null) ...[
            const SizedBox(height: 16),
            StatusTimeline(step: step, stepCount: orderTimelineSteps.length),
          ],
        ],
      ),
    );
  }
}

/// The order-placed moment.
///
/// Landing here from the pay button used to look exactly like landing here
/// from the orders list two days later: the same rectangle, the same words.
/// The peak of an ordering flow is the confirmation, and this is the one place
/// in the shop where a flourish is earned — so it is a single check that draws
/// itself in once, not a celebration that repeats on every visit.
class _PlacedCheck extends StatefulWidget {
  const _PlacedCheck();

  @override
  State<_PlacedCheck> createState() => _PlacedCheckState();
}

class _PlacedCheckState extends State<_PlacedCheck>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 420),
  );

  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // Not initState: reading MediaQuery there registers an inherited-widget
    // dependency before the element is ready for one, which Flutter asserts
    // on. This is the first callback where the query is legal, and the flag
    // keeps a later dependency change from replaying the animation.
    if (_started) return;
    _started = true;
    // Under Remove animations the mark is simply already there — the same
    // information without the movement.
    if (MediaQuery.disableAnimationsOf(context)) {
      _c.value = 1;
    } else {
      _c.forward();
    }
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ScaleTransition(
      scale: CurvedAnimation(
        parent: _c,
        // ease-out-quart: confident arrival, no bounce.
        curve: const Cubic(0.25, 1, 0.5, 1),
      ),
      child: Semantics(
        label: 'Order placed',
        child: Container(
          width: 28,
          height: 28,
          decoration: BoxDecoration(
            color: context.soma.primary,
            shape: BoxShape.circle,
          ),
          child: Icon(Icons.check, size: 18, color: context.soma.onPrimary),
        ),
      ),
    );
  }
}

class _CancelButton extends ConsumerStatefulWidget {
  const _CancelButton({required this.orderId});

  final String orderId;

  @override
  ConsumerState<_CancelButton> createState() => _CancelButtonState();
}

class _CancelButtonState extends ConsumerState<_CancelButton> {
  bool _busy = false;

  Future<void> _cancel() async {
    setState(() => _busy = true);
    try {
      await ref.read(shopApiProvider).cancelOrder(widget.orderId);
      ref.invalidate(shopOrderProvider(widget.orderId));
      ref.invalidate(shopOrdersProvider);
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
    return OutlinedButton(
      onPressed: _busy ? null : _cancel,
      style: OutlinedButton.styleFrom(
        minimumSize: const Size.fromHeight(52),
        side: BorderSide(color: context.soma.danger, width: 1.5),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
        ),
      ),
      child: Text(_busy ? 'Cancelling…' : 'Cancel order',
          style: context.text.button.copyWith(color: context.soma.danger)),
    );
  }
}
