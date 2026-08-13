import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../../shared/utils/money.dart';
import '../../../shared/widgets/confirm_dialog.dart';
import '../../../shared/widgets/quantity_stepper.dart';
import '../domain/entities.dart';
import 'shop_controller.dart';
import 'widgets/shop_image.dart';
import 'widgets/write_review.dart';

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
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            d.store.name,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: context.text.h3,
                          ),
                          if (d.store.ratingCount > 0)
                            _RatingChip(
                              avg: d.store.ratingAvg,
                              count: d.store.ratingCount,
                            ),
                        ],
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
                child: ListView(
                  padding: const EdgeInsets.fromLTRB(22, 8, 22, 24),
                  children: [
                    if (d.items.isEmpty)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 24),
                        child: Center(
                          child: Text('No items available right now.',
                              style: context.text.caption),
                        ),
                      )
                    else
                      for (var i = 0; i < d.items.length; i++) ...[
                        if (i > 0)
                          Divider(height: 20, color: context.soma.border),
                        _ItemRow(
                          item: d.items[i],
                          store: d.store,
                          quantity: cart.storeId == storeId
                              ? cart.quantityOf(d.items[i].id)
                              : 0,
                        ),
                      ],
                    const SizedBox(height: 24),
                    _ReviewsSection(storeId: storeId),
                  ],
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
          ShopImage(
            url: item.photoUrl,
            width: 56,
            height: 56,
            icon: Icons.restaurant_menu,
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

class _RatingChip extends StatelessWidget {
  const _RatingChip({required this.avg, required this.count});

  final double avg;
  final int count;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 2),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.star_rounded, size: 16, color: context.soma.primary),
          const SizedBox(width: 4),
          Text('${avg.toStringAsFixed(1)} · $count review${count == 1 ? '' : 's'}',
              style: context.text.caption),
        ],
      ),
    );
  }
}

/// The store's reviews, with a "write a review" action. Whether a customer is
/// eligible (has a delivered order) is enforced by the backend — the button is
/// always shown and a 403 is surfaced as a friendly message.
class _ReviewsSection extends ConsumerWidget {
  const _ReviewsSection({required this.storeId});

  final String storeId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final reviews = ref.watch(storeReviewsProvider(storeId));
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Text('Reviews', style: context.text.titleM),
            const Spacer(),
            TextButton(
              onPressed: () => writeReview(context, ref, storeId),
              child: Text('Write a review',
                  style: context.text.labelBold
                      .copyWith(color: context.soma.primary)),
            ),
          ],
        ),
        const SizedBox(height: 8),
        reviews.when(
          loading: () => const Padding(
            padding: EdgeInsets.all(12),
            child: Center(child: CircularProgressIndicator()),
          ),
          error: (_, __) => Text('Couldn\'t load reviews.',
              style: context.text.caption),
          data: (list) => list.isEmpty
              ? Text('No reviews yet — be the first.',
                  style: context.text.caption)
              : Column(
                  children: [for (final r in list) _ReviewTile(review: r)],
                ),
        ),
      ],
    );
  }
}

class _ReviewTile extends StatelessWidget {
  const _ReviewTile({required this.review});

  final Review review;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              for (var i = 1; i <= 5; i++)
                Icon(
                  i <= review.rating
                      ? Icons.star_rounded
                      : Icons.star_outline_rounded,
                  size: 16,
                  color: context.soma.primary,
                ),
              const SizedBox(width: 8),
              Text(review.authorName, style: context.text.caption),
            ],
          ),
          if (review.comment?.isNotEmpty == true) ...[
            const SizedBox(height: 4),
            Text(review.comment!, style: context.text.body),
          ],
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
