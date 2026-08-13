import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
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
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 6, 22, 10),
              child: Row(
                children: [
                  const SomaBackButton(),
                  const SizedBox(width: 14),
                  Text('Your cart', style: context.text.h3),
                ],
              ),
            ),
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
                            padding: const EdgeInsets.symmetric(vertical: 8),
                            child: Row(
                              children: [
                                if (line.item.photoUrl != null) ...[
                                  ShopImage(
                                    url: line.item.photoUrl,
                                    width: 44,
                                    height: 44,
                                    icon: Icons.restaurant_menu,
                                  ),
                                  const SizedBox(width: 12),
                                ],
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(line.item.name,
                                          style: context.text.label),
                                      const SizedBox(height: 2),
                                      Text(money(line.item.price),
                                          style: context.text.caption),
                                    ],
                                  ),
                                ),
                                _QtyStepper(
                                  quantity: line.quantity,
                                  onAdd: () =>
                                      notifier.increment(line.item.id),
                                  onRemove: () =>
                                      notifier.decrement(line.item.id),
                                ),
                                const SizedBox(width: 12),
                                Text(money(line.lineTotal),
                                    style: context.text.labelBold),
                              ],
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
                        const Spacer(),
                        Text(money(cart.subtotal), style: context.text.titleM),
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

class _QtyStepper extends StatelessWidget {
  const _QtyStepper({
    required this.quantity,
    required this.onAdd,
    required this.onRemove,
  });

  final int quantity;
  final VoidCallback onAdd;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) {
    Widget btn(IconData icon, VoidCallback onTap) => InkWell(
          customBorder: const CircleBorder(),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(4),
            child: Icon(icon, size: 20, color: context.soma.primary),
          ),
        );
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
      decoration: BoxDecoration(
        color: context.soma.primaryTint,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        border: Border.all(color: context.soma.primary, width: 1.5),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          btn(Icons.remove, onRemove),
          SizedBox(
            width: 22,
            child: Text('$quantity',
                textAlign: TextAlign.center, style: context.text.labelBold),
          ),
          btn(Icons.add, onAdd),
        ],
      ),
    );
  }
}
