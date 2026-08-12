import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../domain/entities.dart';
import 'shop_controller.dart';
import 'widgets/shop_image.dart';

/// Screen: a store's catalog. Add items to the cart, then view the cart.
class StoreScreen extends ConsumerWidget {
  const StoreScreen({super.key, required this.storeId});

  final String storeId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final detail = ref.watch(storeDetailProvider(storeId));
    final cart = ref.watch(cartControllerProvider);
    final showCartBar = !cart.isEmpty && cart.storeId == storeId;

    return Scaffold(
      body: SafeArea(
        child: detail.when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => Center(
            child: Padding(
              padding: const EdgeInsets.all(32),
              child: Text(asApiException(e).message,
                  style: context.text.body, textAlign: TextAlign.center),
            ),
          ),
          data: (d) => Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(22, 6, 22, 10),
                child: Row(
                  children: [
                    const SomaBackButton(),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Text(
                        d.store.name,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: context.text.h3,
                      ),
                    ),
                  ],
                ),
              ),
              if (d.store.bannerUrl != null)
                Padding(
                  padding: const EdgeInsets.fromLTRB(22, 0, 22, 4),
                  child: ShopImage(
                    url: d.store.bannerUrl,
                    width: double.infinity,
                    height: 140,
                    borderRadius: SomaSpacing.radiusCard,
                  ),
                ),
              Expanded(
                child: d.items.isEmpty
                    ? Center(
                        child: Text('No items available right now.',
                            style: context.text.caption),
                      )
                    : ListView.separated(
                        padding: const EdgeInsets.fromLTRB(22, 8, 22, 24),
                        itemCount: d.items.length,
                        separatorBuilder: (_, __) =>
                            Divider(height: 20, color: context.soma.border),
                        itemBuilder: (_, i) => _ItemRow(
                          item: d.items[i],
                          store: d.store,
                          quantity: cart.storeId == storeId
                              ? cart.quantityOf(d.items[i].id)
                              : 0,
                        ),
                      ),
              ),
              if (showCartBar)
                _CartBar(
                  count: cart.itemCount,
                  subtotal: cart.subtotal,
                  onTap: () => context.push('/shop/cart'),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ItemRow extends ConsumerWidget {
  const _ItemRow({
    required this.item,
    required this.store,
    required this.quantity,
  });

  final StoreItem item;
  final Store store;
  final int quantity;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final cart = ref.read(cartControllerProvider.notifier);
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (item.photoUrl != null) ...[
          ShopImage(
            url: item.photoUrl,
            width: 56,
            height: 56,
            icon: Icons.restaurant_menu,
          ),
          const SizedBox(width: 12),
        ],
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(item.name, style: context.text.label),
              const SizedBox(height: 2),
              if (item.description?.isNotEmpty == true) ...[
                Text(
                  item.description!,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.caption,
                ),
                const SizedBox(height: 4),
              ],
              Text(money(item.price), style: context.text.labelBold),
            ],
          ),
        ),
        const SizedBox(width: 12),
        if (quantity == 0)
          _AddButton(onTap: () => cart.add(item, store))
        else
          _Stepper(
            quantity: quantity,
            onAdd: () => cart.add(item, store),
            onRemove: () => cart.decrement(item.id),
          ),
      ],
    );
  }
}

class _AddButton extends StatelessWidget {
  const _AddButton({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        decoration: BoxDecoration(
          color: context.soma.primaryTint,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
          border: Border.all(color: context.soma.primary, width: 1.5),
        ),
        child: Text('Add',
            style: context.text.labelBold.copyWith(color: context.soma.primary)),
      ),
    );
  }
}

class _Stepper extends StatelessWidget {
  const _Stepper({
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
            width: 24,
            child: Text('$quantity',
                textAlign: TextAlign.center, style: context.text.labelBold),
          ),
          btn(Icons.add, onAdd),
        ],
      ),
    );
  }
}

class _CartBar extends StatelessWidget {
  const _CartBar({
    required this.count,
    required this.subtotal,
    required this.onTap,
  });

  final int count;
  final double subtotal;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(22, 8, 22, 12),
        child: InkWell(
          borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
          onTap: onTap,
          child: Container(
            height: 56,
            padding: const EdgeInsets.symmetric(horizontal: 20),
            decoration: BoxDecoration(
              color: context.soma.primary,
              borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
            ),
            child: Row(
              children: [
                Text('$count item${count == 1 ? '' : 's'}',
                    style: context.text.button
                        .copyWith(color: context.soma.onPrimary)),
                const Spacer(),
                Text('View cart · ${money(subtotal)}',
                    style: context.text.button
                        .copyWith(color: context.soma.onPrimary)),
                const SizedBox(width: 8),
                Icon(Icons.arrow_forward, color: context.soma.onPrimary, size: 20),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
