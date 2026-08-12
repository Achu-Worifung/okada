import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/utils/money.dart';
import '../../../shared/widgets/confirm_dialog.dart';
import '../../../shared/widgets/error_banner.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/skeleton.dart';
import '../../../shared/widgets/screen_header.dart';
import '../../../shared/widgets/state_view.dart';
import '../../../shared/widgets/status_timeline.dart';
import '../domain/entities.dart';
import 'shop_controller.dart';

/// Screen: a placed order's status, with a link into live delivery tracking
/// once a rider is carrying it.
///
/// This is the emotional centre of the shop flow — money is spent, a store is
/// cooking, a stranger is coming — and it used to be the flattest screen in
/// it: one static tinted rectangle that changed only when the user thought to
/// pull it down. It now shows the same six-step timeline the delivery flow
/// has always had, refreshes itself while the order is moving (see
/// [shopOrderProvider]), and marks the moment the order lands.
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
    final gutter = somaGutter(context);

    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ScreenHeader(
              title: 'Your order',
              trailing: IconButton(
                // The app has a help centre and a report-a-problem flow;
                // neither was reachable from an order until now.
                onPressed: () => context.push('/account/help'),
                tooltip: 'Get help with this order',
                iconSize: 22,
                constraints: const BoxConstraints(
                  minWidth: SomaSpacing.minTapTarget,
                  minHeight: SomaSpacing.minTapTarget,
                ),
                icon: Icon(
                  Icons.help_outline_rounded,
                  color: context.soma.textSecondary,
                ),
              ),
            ),
            Expanded(
              child: order.when(
                loading: () => const SkeletonCards(count: 2),
                error: (e, _) => ErrorRetry(
                  message: asApiException(e).message,
                  onRetry: () => ref.invalidate(shopOrderProvider(orderId)),
                ),
                data: (o) => RefreshIndicator(
                  onRefresh: () =>
                      ref.refresh(shopOrderProvider(orderId).future),
                  color: context.soma.primary,
                  child: ListView(
                    padding: EdgeInsets.fromLTRB(gutter, 8, gutter, 24),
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
                      _Receipt(order: o),
                      const SizedBox(height: 20),
                      if (o.deliveryId != null)
                        PrimaryButton(
                          label: 'Track delivery',
                          trailingArrow: true,
                          onPressed: () => context.push('/track/${o.deliveryId}'),
                        )
                      else if (!o.status.isTerminal)
                        _CancelButton(order: o),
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

  /// "today at 14:20" reads faster than a date for the case that actually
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

/// The timeline, the state, and what it means — the hero of the screen.
class _StatusPanel extends StatelessWidget {
  const _StatusPanel({required this.status, required this.justPlaced});

  final OrderStatus status;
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

class _Receipt extends StatelessWidget {
  const _Receipt({required this.order});

  final ShopOrder order;

  @override
  Widget build(BuildContext context) {
    Widget line(String label, String value, {bool bold = false}) => Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Row(
            children: [
              Expanded(
                child: Text(
                  label,
                  style: bold
                      ? context.text.titleM
                      : context.text.label
                          .copyWith(color: context.soma.textSecondary),
                ),
              ),
              Text(
                value,
                style: bold ? context.text.titleM : context.text.label,
              ),
            ],
          ),
        );

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      ),
      child: Column(
        children: [
          for (final l in order.items)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      '${l.quantity}× ${l.name}',
                      style: context.text.label,
                    ),
                  ),
                  Text(money(l.lineTotal), style: context.text.label),
                ],
              ),
            ),
          Divider(height: 18, color: context.soma.border),
          line('Items', money(order.itemSubtotal)),
          line('Delivery', money(order.deliveryFare)),
          const SizedBox(height: 6),
          line('Total', money(order.total), bold: true),
        ],
      ),
    );
  }
}

class _CancelButton extends ConsumerStatefulWidget {
  const _CancelButton({required this.order});

  final ShopOrder order;

  @override
  ConsumerState<_CancelButton> createState() => _CancelButtonState();
}

class _CancelButtonState extends ConsumerState<_CancelButton> {
  bool _busy = false;
  String? _error;

  Future<void> _cancel() async {
    final order = widget.order;
    // One tap used to cancel a paid order outright — from the same position
    // where "Track delivery" sits on every other order, which is the position
    // a thumb already knows.
    final ok = await confirmAction(
      context,
      title: 'Cancel this order?',
      message: '${order.storeName}, ${money(order.total)}. '
          "If the store has already started, you may not be able to order "
          'the same thing again right away.',
      confirmLabel: 'Cancel order',
      keepLabel: 'Keep it',
    );
    if (!ok || !mounted) return;

    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(shopApiProvider).cancelOrder(order.id);
      ref.invalidate(shopOrderProvider(order.id));
      ref.invalidate(shopOrdersProvider);
    } catch (error) {
      // Persistent, not a snackbar: this one is about money.
      if (mounted) setState(() => _error = asApiException(error).message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        if (_error != null) ...[
          ErrorBanner(
            message: _error!,
            fallback: "We couldn't cancel the order. Check your connection "
                'and try again.',
          ),
          const SizedBox(height: 12),
        ],
        Semantics(
          button: true,
          enabled: !_busy,
          label: _busy ? 'Cancelling order' : 'Cancel order',
          excludeSemantics: true,
          child: OutlinedButton(
            onPressed: _busy ? null : _cancel,
            style: OutlinedButton.styleFrom(
              minimumSize: const Size.fromHeight(52),
              side: BorderSide(color: context.soma.danger, width: 1.5),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
              ),
            ),
            child: Text(
              _busy ? 'Cancelling…' : 'Cancel order',
              style: context.text.button.copyWith(color: context.soma.danger),
            ),
          ),
        ),
      ],
    );
  }
}
