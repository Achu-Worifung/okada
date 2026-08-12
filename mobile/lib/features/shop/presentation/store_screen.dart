import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/utils/money.dart';
import '../../../shared/widgets/confirm_dialog.dart';
import '../../../shared/widgets/quantity_stepper.dart';
import '../../../shared/widgets/remote_thumb.dart';
import '../../../shared/widgets/skeleton.dart';
import '../../../shared/widgets/screen_header.dart';
import '../../../shared/widgets/state_view.dart';
import '../domain/entities.dart';
import 'cart_bar.dart';
import 'shop_controller.dart';

/// Screen: a store's catalog. Add items to the cart, then view the cart.
class StoreScreen extends ConsumerWidget {
  const StoreScreen({super.key, required this.storeId});

  final String storeId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final detail = ref.watch(storeDetailProvider(storeId));
    final cart = ref.watch(cartControllerProvider);
    final gutter = somaGutter(context);

    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            // The header sits outside the async switch on purpose. It used to
            // live inside `data:`, which meant a slow network or a failed
            // fetch left the screen with no back button at all — the user saw
            // a spinner and nothing else, with only the system gesture to
            // escape by.
            ScreenHeader(title: detail.valueOrNull?.store.name ?? 'Store'),
            Expanded(
              child: detail.when(
                // A skeleton, not a spinner: it says what is about to arrive
                // and roughly how much of it, which matters most on exactly
                // the slow connections this app is built for. The rest of the
                // app already does this; the catalog was a holdout.
                loading: () => const SkeletonRows(count: 7, leadingSize: 56),
                error: (e, _) => ErrorRetry(
                  message: asApiException(e).message,
                  onRetry: () => ref.invalidate(storeDetailProvider(storeId)),
                ),
                data: (d) => RefreshIndicator(
                  onRefresh: () =>
                      ref.refresh(storeDetailProvider(storeId).future),
                  color: context.soma.primary,
                  child: d.items.isEmpty
                      ? const EmptyState(
                          icon: Icons.inventory_2_outlined,
                          title: 'Nothing for sale right now',
                          body: 'This store has no items available at the '
                              'moment. Pull down to refresh, or browse '
                              'another store.',
                        )
                      : ListView.separated(
                          padding: EdgeInsets.fromLTRB(gutter, 8, gutter, 24),
                          itemCount: d.items.length,
                          separatorBuilder: (_, __) =>
                              Divider(height: 24, color: context.soma.divider),
                          itemBuilder: (_, i) => _ItemRow(
                            item: d.items[i],
                            store: d.store,
                            quantity: cart.storeId == storeId
                                ? cart.quantityOf(d.items[i].id)
                                : 0,
                          ),
                        ),
                ),
              ),
            ),
            CartBar(cart: cart, onTap: () => context.push('/shop/cart')),
          ],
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

  /// Adds to the cart, asking first when doing so would throw away a cart
  /// filled at a different store.
  ///
  /// The controller used to just do it: eight items from one store gone the
  /// moment you tapped Add in another, with no dialog, no snackbar and no
  /// undo. One order means one store's one delivery, so the constraint is
  /// real — but it is the app's constraint, and the user has to agree to it.
  Future<void> _add(BuildContext context, WidgetRef ref) async {
    final cart = ref.read(cartControllerProvider.notifier);
    if (cart.wouldReplaceCart(store.id)) {
      final current = ref.read(cartControllerProvider);
      final count = current.itemCount;
      final ok = await confirmAction(
        context,
        title: 'Start a new cart?',
        message: 'Your cart has ${count == 1 ? '1 item' : '$count items'} '
            'from ${current.storeName}. An order goes to one store, so '
            'adding ${item.name} from ${store.name} clears it.',
        confirmLabel: 'Start new cart',
        keepLabel: 'Keep my cart',
      );
      if (!ok) return;
    }
    cart.add(item, store);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    // `is_available` was parsed and never used. An item the seller has turned
    // off stays listed — with its price, so the customer knows what it costs
    // when it comes back — but can't be added.
    final available = item.isAvailable;

    return Opacity(
      opacity: available ? 1 : 0.55,
      child: Row(
        children: [
          RemoteThumb(
            path: item.photoPath,
            fallbackIcon: Icons.local_mall_outlined,
            size: 56,
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(item.name, style: context.text.label),
                if (item.description?.isNotEmpty == true) ...[
                  const SizedBox(height: 2),
                  Text(
                    item.description!,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.caption,
                  ),
                ],
                const SizedBox(height: 6),
                // The price is the row's second-most-important fact and now
                // reads like it: titleM against the 15px name, rather than
                // the 14px labelBold that made the two compete.
                Text(
                  available
                      ? money(item.price)
                      : '${money(item.price)} · Sold out',
                  style: context.text.titleM,
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          if (!available)
            const SizedBox.shrink()
          else if (quantity == 0)
            AddToCartButton(
              itemName: item.name,
              onTap: () => _add(context, ref),
            )
          else
            QuantityStepper(
              quantity: quantity,
              itemName: item.name,
              onAdd: () =>
                  ref.read(cartControllerProvider.notifier).add(item, store),
              onRemove: () => ref
                  .read(cartControllerProvider.notifier)
                  .decrement(item.id),
            ),
        ],
      ),
    );
  }
}
