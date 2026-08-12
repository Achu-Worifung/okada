import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/utils/money.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/quantity_stepper.dart';
import '../../../shared/widgets/remote_thumb.dart';
import '../../../shared/widgets/screen_header.dart';
import '../../../shared/widgets/state_view.dart';
import 'shop_controller.dart';

/// Screen: review the cart before checkout.
class CartScreen extends ConsumerWidget {
  const CartScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final cart = ref.watch(cartControllerProvider);
    final notifier = ref.read(cartControllerProvider.notifier);
    final gutter = somaGutter(context);

    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            // The store's name, not "Your cart": a cart holds one store's
            // items, and naming it is what makes the one-store rule legible
            // before the dialog has to explain it.
            ScreenHeader(title: cart.storeName ?? 'Your cart'),
            Expanded(
              child: cart.isEmpty
                  ? EmptyState(
                      icon: Icons.shopping_bag_outlined,
                      title: 'Your cart is empty',
                      body: 'Items you add from a store show up here, ready '
                          'to send to your door.',
                      actionLabel: 'Browse stores',
                      onAction: () => context.go('/shop'),
                    )
                  : ListView(
                      padding: EdgeInsets.fromLTRB(gutter, 8, gutter, 16),
                      children: [
                        for (final line in cart.lines)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 6),
                            child: _CartLineRow(
                              name: line.item.name,
                              photoPath: line.item.photoPath,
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
                padding: EdgeInsets.fromLTRB(gutter, 0, gutter, 16),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Row(
                      children: [
                        Text('Subtotal', style: context.text.label),
                        const SizedBox(width: 12),
                        // Flexible, because a large order at a large system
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
                      'Delivery is priced by how far the rider has to ride, '
                      'and added at checkout.',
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
///
/// The stepper here and the one on the catalog were separate widgets differing
/// by two logical pixels of count-box width. They are one widget now
/// ([QuantityStepper]), which is also how both inherited the 48 dp targets and
/// the screen-reader labels in a single change.
class _CartLineRow extends StatelessWidget {
  const _CartLineRow({
    required this.name,
    required this.photoPath,
    required this.unitPrice,
    required this.lineTotal,
    required this.quantity,
    required this.onAdd,
    required this.onRemove,
  });

  final String name;
  final String? photoPath;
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
        RemoteThumb(
          path: photoPath,
          fallbackIcon: Icons.local_mall_outlined,
          size: 48,
          radius: 12,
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
