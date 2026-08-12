import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../domain/entities.dart';
import 'shop_controller.dart';
import 'widgets/write_review.dart';

/// Screen: a placed order's status, with a link into live delivery tracking
/// once a rider is carrying it.
class OrderStatusScreen extends ConsumerWidget {
  const OrderStatusScreen({super.key, required this.orderId});

  final String orderId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final order = ref.watch(shopOrderProvider(orderId));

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
                  Text('Your order', style: context.text.h3),
                ],
              ),
            ),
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
                      _StatusBanner(status: o.status),
                      const SizedBox(height: 20),
                      Text(o.storeName, style: context.text.labelBold),
                      const SizedBox(height: 4),
                      Text(o.dropoffAddress, style: context.text.caption),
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
                                      child: Text('${line.quantity}× ${line.name}',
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
                                Text('Total', style: context.text.titleM),
                                const Spacer(),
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
                          o.storeId.isNotEmpty) ...[
                        const SizedBox(height: 12),
                        OutlinedButton.icon(
                          onPressed: () => writeReview(context, ref, o.storeId),
                          style: OutlinedButton.styleFrom(
                            minimumSize: const Size.fromHeight(52),
                            side: BorderSide(
                                color: context.soma.primary, width: 1.5),
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(
                                  SomaSpacing.radiusButton),
                            ),
                          ),
                          icon: Icon(Icons.star_rounded,
                              color: context.soma.primary),
                          label: Text('Rate this store',
                              style: context.text.button
                                  .copyWith(color: context.soma.primary)),
                        ),
                      ],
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

class _StatusBanner extends StatelessWidget {
  const _StatusBanner({required this.status});

  final OrderStatus status;

  @override
  Widget build(BuildContext context) {
    final cancelled = status == OrderStatus.cancelled;
    final bg = cancelled ? context.soma.dangerTint : context.soma.primaryTint;
    final fg = cancelled ? context.soma.danger : context.soma.primary;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 18),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      ),
      child: Row(
        children: [
          Icon(
            cancelled ? Icons.cancel_outlined : Icons.local_shipping_outlined,
            color: fg,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text(status.label,
                style: context.text.titleM.copyWith(color: fg)),
          ),
        ],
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
