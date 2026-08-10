import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/skeleton.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../domain/entities.dart';
import 'shop_controller.dart';

/// Screen: the customer's marketplace orders.
class OrdersScreen extends ConsumerWidget {
  const OrdersScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final orders = ref.watch(shopOrdersProvider);

    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 6, 22, 10),
              child: Row(
                children: [
                  const SomaBackButton(),
                  const SizedBox(width: 14),
                  Text('My orders', style: context.text.h3),
                ],
              ),
            ),
            Expanded(
              child: orders.when(
                loading: () => const SkeletonCards(),
                error: (e, _) => Center(
                  child: Padding(
                    padding: const EdgeInsets.all(32),
                    child: Text(asApiException(e).message,
                        style: context.text.body, textAlign: TextAlign.center),
                  ),
                ),
                data: (list) => list.isEmpty
                    ? Center(
                        child: Text('No orders yet.', style: context.text.body))
                    : RefreshIndicator(
                        onRefresh: () =>
                            ref.refresh(shopOrdersProvider.future),
                        color: context.soma.primary,
                        child: ListView.separated(
                          padding: const EdgeInsets.fromLTRB(22, 8, 22, 24),
                          itemCount: list.length,
                          separatorBuilder: (_, __) => const SizedBox(height: 12),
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
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      onTap: () => context.push('/shop/order/${order.id}'),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: context.soma.surface,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
          border: Border.all(color: context.soma.border, width: 1.5),
        ),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(order.storeName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.text.label),
                  const SizedBox(height: 4),
                  Text('${order.items.length} item(s) · ${money(order.total)}',
                      style: context.text.caption),
                ],
              ),
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
              decoration: BoxDecoration(
                color: cancelled
                    ? context.soma.dangerTint
                    : context.soma.primaryTint,
                borderRadius: BorderRadius.circular(20),
              ),
              child: Text(
                order.status.label,
                style: context.text.small.copyWith(
                  color: cancelled ? context.soma.danger : context.soma.primary,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
