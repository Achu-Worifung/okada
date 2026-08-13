import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/quantity_stepper.dart';
import '../../../shared/widgets/screen_header.dart';
import '../../../shared/utils/money.dart';
import 'shop_controller.dart';
import 'widgets/shop_image.dart';

/// Screen: review the cart before checkout.
class CartScreen extends ConsumerWidget {
  const CartScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final cart = ref.watch(cartControllerProvider);
    final notifier = ref.read(cartControllerProvider.notifier);

    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            const ScreenHeader(title: 'Your cart'),
            Expanded(
              child: cart.isEmpty
                  ? Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.shopping_bag_outlined,
                              size: 44, color: context.soma.textMuted),
                          const SizedBox(height: 12),
                          Text('Your cart is empty', style: context.text.titleM),
                        ],
                      ),
                    )
                  : ListView(
                      padding: const EdgeInsets.fromLTRB(22, 8, 22, 16),
                      children: [
                        if (cart.storeName != null)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 12),
                            child: Text(cart.storeName!,
                                style: context.text.labelBold),
                          ),
                        for (final line in cart.lines)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 6),
                            child: _CartLineRow(
                              name: line.item.name,
                              photoUrl: line.item.photoUrl,
                              unitPrice: line.item.price,
                              lineTotal: line.lineTotal,
                              quantity: line.quantity,
                              onAdd: () => notifier.increment(line.item.id),
                              onRemove: () => notifier.decrement(line.item.id),
                            ),
                          ),
                      ],
                    ),
            ),
            if (!cart.isEmpty)
              Padding(
                padding: const EdgeInsets.fromLTRB(22, 0, 22, 16),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Row(
                      children: [
                        Text('Subtotal', style: context.text.label),
                        const SizedBox(width: 12),
                        // Expanded, because a large order at a large system
                        // font makes the amount the widest thing on screen.
                        Expanded(
                          child: Text(
                            money(cart.subtotal),
                            textAlign: TextAlign.right,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: context.text.titleM,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Delivery is added at checkout, based on your address.',
                      style: context.text.caption,
                    ),
                    const SizedBox(height: 12),
                    PrimaryButton(
                      label: 'Checkout',
                      trailingArrow: true,
                      onPressed: () => context.push('/shop/checkout'),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// One line of the cart: thumbnail, name, unit price, stepper, line total.
class _CartLineRow extends StatelessWidget {
  const _CartLineRow({
    required this.name,
    required this.photoUrl,
    required this.unitPrice,
    required this.lineTotal,
    required this.quantity,
    required this.onAdd,
    required this.onRemove,
  });

  final String name;
  final String? photoUrl;
  final double unitPrice;
  final double lineTotal;
  final int quantity;
  final VoidCallback onAdd;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) {
    // The line total sits in the text column rather than in a right-hand rail.
    // A rail cost 82 dp of fixed width next to a 48 dp thumbnail and a 120 dp
    // stepper, which on a 320 dp phone left the name negative space to live in
    // — the row overflowed before the font was even turned up. It also reads
    // better here: the total is the number being scanned, so it belongs with
    // the thing it's the total of.
    return Row(
      children: [
        ShopImage(
          url: photoUrl,
          width: 48,
          height: 48,
          icon: Icons.local_mall_outlined,
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Semantics(
            container: true,
            label: '$name, $quantity at ${money(unitPrice)} each, '
                '${money(lineTotal)}',
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  name,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.label,
                ),
                const SizedBox(height: 2),
                Text(
                  money(lineTotal),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.labelBold,
                ),
                Text(
                  '${money(unitPrice)} each',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.caption,
                ),
              ],
            ),
          ),
        ),
        const SizedBox(width: 8),
        QuantityStepper(
          quantity: quantity,
          itemName: name,
          onAdd: onAdd,
          onRemove: onRemove,
        ),
      ],
    );
  }
}
