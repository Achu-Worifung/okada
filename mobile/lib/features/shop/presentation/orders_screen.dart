import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/utils/money.dart';
import '../../../shared/widgets/skeleton.dart';
import '../../../shared/widgets/screen_header.dart';
import '../../../shared/widgets/state_view.dart';
import '../domain/entities.dart';
import 'shop_controller.dart';

/// Screen: the customer's marketplace orders.
class OrdersScreen extends ConsumerWidget {
  const OrdersScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final orders = ref.watch(shopOrdersProvider);
    final gutter = somaGutter(context);

    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const ScreenHeader(title: 'My orders'),
            Expanded(
              child: orders.when(
                loading: () => const SkeletonCards(),
                error: (e, _) => ErrorRetry(
                  message: asApiException(e).message,
                  onRetry: () => ref.invalidate(shopOrdersProvider),
                ),
                data: (list) => RefreshIndicator(
                  onRefresh: () => ref.refresh(shopOrdersProvider.future),
                  color: context.soma.primary,
                  child: list.isEmpty
                      ? EmptyState(
                          icon: Icons.receipt_long_outlined,
                          title: 'No orders yet',
                          body: 'Order from a store near you and a rider '
                              'brings it over. Your orders and their status '
                              'live here.',
                          actionLabel: 'Browse stores',
                          onAction: () => context.go('/shop'),
                        )
                      : ListView.separated(
                          padding: EdgeInsets.fromLTRB(gutter, 8, gutter, 24),
                          itemCount: list.length,
                          separatorBuilder: (_, __) =>
                              const SizedBox(height: 12),
                          itemBuilder: (_, i) => _OrderCard(order: list[i]),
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

class _OrderCard extends StatelessWidget {
  const _OrderCard({required this.order});

  final ShopOrder order;

  @override
  Widget build(BuildContext context) {
    final cancelled = order.status == OrderStatus.cancelled;
    final count = order.items.length;
    final items = count == 1 ? '1 item' : '$count items';
    final when = DateFormat.MMMd().add_Hm().format(order.createdAt.toLocal());

    return Semantics(
      button: true,
      label: '${order.storeName}, $items, ${money(order.total)}, '
          '${order.status.label}, ordered $when',
      excludeSemantics: true,
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        onTap: () => context.push('/shop/order/${order.id}'),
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
              Row(
                children: [
                  Expanded(
                    child: Text(
                      order.storeName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.text.label,
                    ),
                  ),
                  const SizedBox(width: 10),
                  _StatusChip(status: order.status, cancelled: cancelled),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                // Two orders from the same store were indistinguishable in
                // this list: `created_at` came off the wire and was dropped.
                '$items · ${money(order.total)} · $when',
                style: context.text.caption,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _StatusChip extends StatelessWidget {
  const _StatusChip({required this.status, required this.cancelled});

  final OrderStatus status;
  final bool cancelled;

  @override
  Widget build(BuildContext context) {
    final soma = context.soma;
    // Delivered is done, not live, so it drops out of Signal Green into a
    // neutral: green means "go / active / on its way", and a finished order
    // is none of those.
    final done = status == OrderStatus.delivered;
    final Color bg;
    final Color fg;
    if (cancelled) {
      bg = soma.dangerTint;
      fg = soma.danger;
    } else if (done) {
      bg = soma.surfaceRaised;
      fg = soma.textSlate;
    } else {
      bg = soma.primaryTint;
      fg = soma.primaryTextOnTint;
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusPill),
      ),
      child: Text(
        status.label,
        style: context.text.small.copyWith(
          color: fg,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}
