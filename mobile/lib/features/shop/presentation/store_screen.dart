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
import '../../../shared/widgets/screen_header.dart';
import '../../../shared/widgets/skeleton.dart';
import '../../../shared/widgets/state_view.dart';
import '../domain/cart_draft.dart';
import '../domain/entities.dart';
import 'cart_bar.dart';
import 'shop_controller.dart';
import 'widgets/choose_options.dart';
import 'widgets/shop_image.dart';
import 'widgets/write_review.dart';

/// Screen: a store's catalog. Add items to the cart, then view the cart.
///
/// The header sits *outside* the async switch on purpose. It used to live in
/// the `data:` branch, so a customer who hit a slow catalog or a 500 got a
/// screen with no back button and no title — nothing to press and nothing
/// naming where they were. The chrome of a screen is not part of its payload.
class StoreScreen extends ConsumerStatefulWidget {
  const StoreScreen({super.key, required this.storeId});

  final String storeId;

  @override
  ConsumerState<StoreScreen> createState() => _StoreScreenState();
}

class _StoreScreenState extends ConsumerState<StoreScreen> {
  final _scroll = ScrollController();

  /// Anchors the reviews section so the rating in the header can jump to it.
  final _reviewsKey = GlobalKey();

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  /// Takes the customer from the header's rating to the reviews behind it.
  ///
  /// Two moves rather than one: the section is the last child of a lazy list,
  /// so on a forty-item menu it isn't built yet and has no context to scroll
  /// to. Running to the end of the list mounts it, and only then can
  /// [Scrollable.ensureVisible] put the *heading* on screen rather than the
  /// last review.
  Future<void> _showReviews() async {
    if (!_scroll.hasClients) return;
    final instant = MediaQuery.disableAnimationsOf(context);
    if (instant) {
      _scroll.jumpTo(_scroll.position.maxScrollExtent);
    } else {
      await _scroll.animateTo(
        _scroll.position.maxScrollExtent,
        duration: const Duration(milliseconds: 320),
        curve: Curves.easeOutCubic,
      );
    }
    if (!mounted) return;
    // Read *after* the scroll, so this is the element the run to the end of
    // the list just mounted rather than a stale one from before it.
    final anchor = _reviewsKey.currentContext;
    if (anchor == null || !anchor.mounted) return;
    await Scrollable.ensureVisible(
      anchor,
      duration: instant ? Duration.zero : const Duration(milliseconds: 180),
      curve: Curves.easeOutCubic,
    );
  }

  Future<void> _refresh() async {
    ref.invalidate(storeReviewsProvider(widget.storeId));
    ref.invalidate(storeDetailProvider(widget.storeId));
    await ref.read(storeDetailProvider(widget.storeId).future);
  }

  @override
  Widget build(BuildContext context) {
    final storeId = widget.storeId;
    final detail = ref.watch(storeDetailProvider(storeId));
    final cart = ref.watch(cartControllerProvider);
    // The bar shows this store's cart or nothing. An empty draft is how the
    // shared CartBar is told to collapse — it animates itself out rather than
    // being unmounted, which is why it can be mounted unconditionally.
    final myCart = cart.storeId == storeId ? cart : const CartDraft();
    final store = detail.valueOrNull?.store;
    final gutter = somaGutter(context);

    return Scaffold(
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) => Column(
            children: [
              ScreenHeader(
                title: store?.name ?? 'Store',
                trailing: store != null && store.ratingCount > 0
                    ? _RatingChip(
                        avg: store.ratingAvg,
                        count: store.ratingCount,
                        onTap: _showReviews,
                      )
                    : null,
              ),
              Expanded(
                child: detail.when(
                  // A skeleton, not a spinner: on the connections this app is
                  // built for the gap is seconds, and a bare spinner can't tell
                  // the user whether four rows or forty are coming.
                  loading: () => SkeletonRows(
                    count: 7,
                    leadingSize: 56,
                    padding: EdgeInsets.symmetric(
                      horizontal: gutter,
                      vertical: 14,
                    ),
                  ),
                  error: (e, _) => RefreshIndicator(
                    onRefresh: _refresh,
                    child: ErrorRetry(
                      message: asApiException(e).message,
                      onRetry: _refresh,
                    ),
                  ),
                  data: (d) => RefreshIndicator(
                    onRefresh: _refresh,
                    child: ListView(
                      controller: _scroll,
                      padding: EdgeInsets.fromLTRB(gutter, 4, gutter, 24),
                      children: [
                        _StoreMeta(store: d.store),
                        if (d.store.bannerUrl != null)
                          Padding(
                            padding: const EdgeInsets.only(top: 12),
                            child: ShopImage(
                              url: d.store.bannerUrl,
                              width: double.infinity,
                              height: 140,
                              borderRadius: SomaSpacing.radiusCard,
                            ),
                          ),
                        const SizedBox(height: 12),
                        if (d.items.isEmpty)
                          // [EmptyState] fills its parent through a scrollable,
                          // so it needs a bounded box to sit inside another
                          // list. A box rather than a hand-written variant: five
                          // spellings of "nothing here" is how the shop got into
                          // this state in the first place.
                          SizedBox(
                            height: 280,
                            child: EmptyState(
                              icon: Icons.storefront_outlined,
                              title: 'Nothing on the menu yet',
                              body:
                                  '${d.store.name} has not listed any items. '
                                  'Pull down to check again.',
                            ),
                          )
                        else
                          for (var i = 0; i < d.items.length; i++) ...[
                            if (i > 0)
                              Divider(height: 20, color: context.soma.divider),
                            _ItemRow(
                              item: d.items[i],
                              store: d.store,
                              quantity: cart.storeId == storeId
                                  ? cart.quantityOf(d.items[i].id)
                                  : 0,
                            ),
                          ],
                        // A rule, not just white space. The reviews stop being a
                        // trailing afterthought of the menu and become their own
                        // part of the page — which is also what the header's
                        // rating now scrolls to.
                        const SizedBox(height: 24),
                        Divider(height: 1, color: context.soma.border),
                        const SizedBox(height: 20),
                        _ReviewsSection(
                          key: _reviewsKey,
                          storeId: storeId,
                          count: d.store.ratingCount,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              // The dock is the one part of the screen that isn't flexible, so
              // it is the one part that can push the layout past the glass. At
              // 200% system font on a 320dp phone a wrapped total and a wrapped
              // note together are most of a screen, and the catalog has nowhere
              // left to go. Capping it keeps the list alive; scrolling *inside*
              // the cap, anchored to the bottom, means the overflow costs the
              // note rather than the money.
              ConstrainedBox(
                constraints: BoxConstraints(
                  maxHeight: constraints.maxHeight * 0.45,
                ),
                child: SingleChildScrollView(
                  reverse: true,
                  physics: const ClampingScrollPhysics(),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      _DeliveryNote(visible: !myCart.isEmpty),
                      CartBar(
                        cart: myCart,
                        onTap: () => context.push('/shop/cart'),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The store's own facts, under its name.
///
/// All three were parsed and none were shown: the store *card* on the previous
/// screen names the neighbourhood, and tapping through to the store itself lost
/// it. Whether the place is open is the first thing a customer wants and the
/// one fact the catalog can't imply — and it is stated in words rather than by
/// a colour, so it survives a screen reader and midday sun alike.
class _StoreMeta extends StatelessWidget {
  const _StoreMeta({required this.store});

  final Store store;

  @override
  Widget build(BuildContext context) {
    final bits = <String>[
      if (!store.isOpen) 'Closed right now',
      if (store.category?.isNotEmpty == true) store.category!,
      if (store.address?.isNotEmpty == true) store.address!,
    ];
    if (bits.isEmpty) return const SizedBox.shrink();
    return Text(
      bits.join(' · '),
      maxLines: 2,
      overflow: TextOverflow.ellipsis,
      style: context.text.caption,
    );
  }
}

/// Says that the number on the cart bar is not the number at the door.
///
/// The fare is distance-priced server-side and can only be quoted once a
/// dropoff is known, so there is no honest estimate to show while browsing —
/// and asking for the location permission to get one, on a screen someone may
/// have opened out of curiosity, is a worse trade. What was there is worse
/// than a missing number though: a subtotal presented as a total, with a
/// customer on a fixed budget discovering three screens later that it wasn't.
/// One line removes the surprise without inventing a figure.
class _DeliveryNote extends StatelessWidget {
  const _DeliveryNote({required this.visible});

  final bool visible;

  @override
  Widget build(BuildContext context) {
    final instant = MediaQuery.disableAnimationsOf(context);
    return AnimatedSwitcher(
      // The cart bar's own timing and curve, so the two read as one thing
      // arriving rather than two.
      duration: Duration(milliseconds: instant ? 0 : 220),
      switchInCurve: const Cubic(0.25, 1, 0.5, 1),
      switchOutCurve: const Cubic(0.25, 1, 0.5, 1),
      transitionBuilder: (child, animation) => SizeTransition(
        sizeFactor: animation,
        axisAlignment: -1,
        child: FadeTransition(opacity: animation, child: child),
      ),
      child: !visible
          ? const SizedBox.shrink(key: ValueKey('fee-hidden'))
          : Padding(
              key: const ValueKey('fee-note'),
              padding: EdgeInsets.fromLTRB(
                somaGutter(context),
                6,
                somaGutter(context),
                0,
              ),
              child: Text(
                'Delivery is priced at checkout, once we know where it goes.',
                style: context.text.caption,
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
        message:
            'Your cart has ${count == 1 ? '1 item' : '$count items'} '
            'from ${current.storeName}. An order goes to one store, so '
            'adding ${item.name} from ${store.name} clears it.',
        confirmLabel: 'Start new cart',
        keepLabel: 'Keep my cart',
      );
      if (!ok) return;
    }

    // Asked *after* the cart-replacement question, so a customer who backs out
    // of that one is never made to pick a size for an item they then lose.
    // A flat item that counts its stock resolves to its counter without asking
    // anything: carrying it makes the line cap at what is actually left.
    ItemVariant? variant = item.stockVariant;
    if (item.hasOptions) {
      if (!context.mounted) return;
      variant = await chooseOptions(context, item);
      if (variant == null) return;
    }
    cart.add(item, store, variant: variant);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    // `is_available` was parsed and never used. An item the seller has turned
    // off stays listed — with its price, so the customer knows what it costs
    // when it comes back — but can't be added. An item whose every option is
    // out of stock is in the same position without the seller touching it.
    final available = item.canOrder;

    // Unavailability is carried by the thumbnail, the price suffix and the
    // chip — never by fading the text. The row used to sit under a blanket
    // Opacity(0.55), which put its muted line at 2.2:1 and its name and price
    // at 4.4:1, both under AA. The row a customer most needs to *read* — is it
    // back, and what does it cost — was the least legible thing on the screen,
    // in an app written for use in direct sun.
    return Row(
      children: [
        Opacity(
          opacity: available ? 1 : 0.45,
          child: ShopImage(
            url: item.photoUrl,
            width: 56,
            height: 56,
            icon: Icons.restaurant_menu,
          ),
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
              //
              // "From" only when the options genuinely cost different
              // amounts: a shirt priced the same in every colour has one
              // price, and hedging it would make the row read as evasive.
              Text(
                available
                    ? item.priceVaries
                          ? 'From ${money(item.displayPrice)}'
                          : money(item.displayPrice)
                    : '${money(item.displayPrice)} · Sold out',
                style: context.text.titleM,
              ),
              // A variant item keeps its Choose button rather than turning
              // into a stepper — a stepper next to three portions can't say
              // which one it would add. The count says the cart isn't empty;
              // the cart screen is where a specific portion is adjusted.
              if (item.hasOptions && quantity > 0) ...[
                const SizedBox(height: 2),
                Text(
                  '$quantity in your cart',
                  style: context.text.caption.copyWith(
                    color: context.soma.primary,
                  ),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(width: 12),
        if (!available)
          const _SoldOutChip()
        else if (item.hasOptions)
          AddToCartButton(
            itemName: item.name,
            label: 'Choose',
            onTap: () => _add(context, ref),
          )
        else if (quantity == 0)
          AddToCartButton(itemName: item.name, onTap: () => _add(context, ref))
        else
          QuantityStepper(
            quantity: quantity,
            itemName: item.name,
            onAdd: () => ref
                .read(cartControllerProvider.notifier)
                .add(item, store, variant: item.stockVariant),
            onRemove: () =>
                ref.read(cartControllerProvider.notifier).decrement(item.id),
          ),
      ],
    );
  }
}

/// Stands where the Add button would be, so an unavailable row still reads as
/// a row rather than a ragged one with a hole in it — and says why in a word,
/// instead of leaving the customer to infer it from a missing control.
class _SoldOutChip extends StatelessWidget {
  const _SoldOutChip();

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: context.soma.surfaceRaised,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusPill),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        child: Text('Sold out', style: context.text.caption),
      ),
    );
  }
}

/// The store's score, and the way to the reviews behind it.
///
/// It was inert text: the one element on the screen a customer would try to
/// tap, sitting next to a reviews section buried under the whole menu.
class _RatingChip extends StatelessWidget {
  const _RatingChip({
    required this.avg,
    required this.count,
    required this.onTap,
  });

  final double avg;
  final int count;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final reviews = count == 1 ? '1 review' : '$count reviews';
    return Semantics(
      button: true,
      label: '${avg.toStringAsFixed(1)} out of 5, $reviews. Show reviews.',
      excludeSemantics: true,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusPill),
        child: ConstrainedBox(
          constraints: const BoxConstraints(
            minHeight: SomaSpacing.minTapTarget,
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 8),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.star_rounded, size: 16, color: context.soma.primary),
                const SizedBox(width: 4),
                // Flexible, because "4.3 · 12 reviews" beside a long store name
                // has nowhere to go on a cover screen or a narrow split pane.
                Flexible(
                  child: Text(
                    '${avg.toStringAsFixed(1)} · $reviews',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.caption,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The store's reviews, and the action to add one — but only for a customer
/// who has actually received an order from here.
///
/// The action used to be unconditional, on the reasoning that the backend
/// enforces eligibility anyway. It does, with a 403 — which meant everyone who
/// could read the page was invited to write a review and then told no after
/// filling in a rating and a comment. Offering an action you will refuse is
/// worse than not offering it: it wastes the tap, and on this app it wastes
/// data too. So the screen asks first, and when the answer is no it says the
/// rule out loud, which is also the thing that makes the reviews below worth
/// reading.
class _ReviewsSection extends ConsumerWidget {
  const _ReviewsSection({
    super.key,
    required this.storeId,
    required this.count,
  });

  final String storeId;

  /// From the store, not from the loaded page: the heading can then say how
  /// much is arriving while it is still arriving.
  final int count;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final reviews = ref.watch(storeReviewsProvider(storeId));
    // Unknown means not yet: a button that appears and then disappears is
    // worse than one that arrives a beat late.
    final eligibility = ref
        .watch(reviewEligibilityProvider(storeId))
        .maybeWhen(data: (e) => e, orElse: () => ReviewEligibility.unknown);
    final note = eligibility.canReview ? null : eligibility.note;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            // Expanded, not Spacer: at 200% system font the heading and the
            // action together are wider than a phone, and a Spacer can't give
            // way.
            Expanded(
              child: Text(
                count > 0 ? 'Reviews ($count)' : 'Reviews',
                style: context.text.titleM,
              ),
            ),
            if (eligibility.canReview)
              TextButton(
                onPressed: () => writeReview(context, ref, storeId),
                style: TextButton.styleFrom(
                  minimumSize: const Size(88, SomaSpacing.minTapTarget),
                  foregroundColor: context.soma.primary,
                ),
                child: Text(
                  'Write a review',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.labelBold.copyWith(
                    color: context.soma.primary,
                  ),
                ),
              ),
          ],
        ),
        if (note != null) ...[
          const SizedBox(height: 2),
          Text(note, style: context.text.caption),
        ],
        const SizedBox(height: 8),
        reviews.when(
          loading: () => const _ReviewsSkeleton(),
          error: (e, _) => _ReviewsFailed(
            message: asApiException(e).message,
            onRetry: () => ref.invalidate(storeReviewsProvider(storeId)),
          ),
          data: (list) => list.isEmpty
              ? Text(
                  eligibility.canReview
                      ? 'No reviews yet — be the first.'
                      : 'No reviews yet.',
                  style: context.text.caption,
                )
              : Column(
                  children: [for (final r in list) _ReviewTile(review: r)],
                ),
        ),
      ],
    );
  }
}

/// Two review-shaped placeholders. The shared [SkeletonRows] can't be used
/// here: it builds an unbounded [ListView], which is fine as the child of an
/// Expanded and an error inside this section's Column.
class _ReviewsSkeleton extends StatelessWidget {
  const _ReviewsSkeleton();

  @override
  Widget build(BuildContext context) {
    return SkeletonGroup(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (var i = 0; i < 2; i++) ...[
            if (i > 0) const SizedBox(height: 16),
            const Skeleton(width: 96, height: 14),
            const SizedBox(height: 8),
            Skeleton(width: 260.0 - i * 40, height: 12),
          ],
        ],
      ),
    );
  }
}

/// Reviews failing is not the catalog failing, so it stays inside the section
/// and keeps its own way back rather than replacing the whole screen.
class _ReviewsFailed extends StatelessWidget {
  const _ReviewsFailed({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
          child: Text(
            message.isEmpty ? "Couldn't load reviews." : message,
            style: context.text.caption,
          ),
        ),
        TextButton(
          onPressed: onRetry,
          style: TextButton.styleFrom(
            minimumSize: const Size(72, SomaSpacing.minTapTarget),
            foregroundColor: context.soma.primary,
          ),
          child: Text(
            'Try again',
            style: context.text.labelBold.copyWith(color: context.soma.primary),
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
          // Five bare icons announced nothing at all to TalkBack — the rating
          // *is* the review, so the review was silent. And four stars differ
          // from five by one hairline outline, a shape-only difference the
          // design system's own rule forbids relying on. The numeral carries
          // the score now; the stars decorate it.
          Semantics(
            // Its own node rather than a merge into whatever is above: the
            // score and the author are one announcement, not fragments picked
            // up alongside the comment.
            container: true,
            label: '${review.rating} out of 5, by ${review.authorName}',
            excludeSemantics: true,
            child: Row(
              children: [
                for (var i = 1; i <= 5; i++)
                  Icon(
                    i <= review.rating
                        ? Icons.star_rounded
                        : Icons.star_outline_rounded,
                    size: 16,
                    color: context.soma.primary,
                  ),
                const SizedBox(width: 6),
                Text('${review.rating}/5', style: context.text.caption),
                const SizedBox(width: 8),
                Flexible(
                  child: Text(
                    review.authorName,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.caption,
                  ),
                ),
              ],
            ),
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
