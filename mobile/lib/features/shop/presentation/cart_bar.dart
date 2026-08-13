import 'package:flutter/material.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/utils/money.dart';
import '../domain/cart_draft.dart';

/// The running cart, docked at the bottom of every browsing screen.
///
/// Two things were wrong with the version this replaces. It only existed on
/// the store screen, so stepping out to the stores list or to "My orders"
/// stranded the cart behind a memory test — *which store was I in?* And it was
/// a hand-built green rectangle standing in for the primary action, which is
/// how it ended up without the Signal Glow, without a busy state, and without
/// a screen-reader name; the three things `PrimaryButton` exists to guarantee.
/// This is still bespoke — a summary bar is not a button — but it now carries
/// all three deliberately.
///
/// It also arrives and leaves rather than popping: a bar that appears between
/// two frames reads as a layout bug, while a short rise reads as *your item
/// went in there*. The whole thing collapses to zero height when the cart is
/// empty, so callers can mount it unconditionally.
class CartBar extends StatelessWidget {
  const CartBar({super.key, required this.cart, required this.onTap});

  final CartDraft cart;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final visible = !cart.isEmpty;
    final instant = MediaQuery.disableAnimationsOf(context);

    return AnimatedSwitcher(
      duration: Duration(milliseconds: instant ? 0 : 220),
      switchInCurve: const Cubic(0.25, 1, 0.5, 1), // ease-out-quart
      // Leaving is quicker than arriving, so an emptied cart doesn't linger.
      switchOutCurve: const Cubic(0.25, 1, 0.5, 1),
      transitionBuilder: (child, animation) => SizeTransition(
        sizeFactor: animation,
        axisAlignment: -1,
        child: FadeTransition(opacity: animation, child: child),
      ),
      child: !visible
          ? const SizedBox.shrink(key: ValueKey('cart-empty'))
          : Padding(
              key: const ValueKey('cart-filled'),
              padding: EdgeInsets.fromLTRB(
                somaGutter(context),
                8,
                somaGutter(context),
                12,
              ),
              child: _Bar(cart: cart, onTap: onTap),
            ),
    );
  }
}

class _Bar extends StatelessWidget {
  const _Bar({required this.cart, required this.onTap});

  final CartDraft cart;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final soma = context.soma;
    final count = cart.itemCount;
    final items = count == 1 ? '1 item' : '$count items';
    final glow = soma.primaryGlow;
    // One row can hold both labels at ordinary type. At 150% and up on a
    // small phone it can't, and flexing only decides *which* half gets
    // truncated — on the first attempt it was the money, which is the one
    // thing a customer will not tap without reading. So past that point the
    // bar stops being a row and becomes two lines.
    final stacked = MediaQuery.textScalerOf(context).scale(14) >= 21;

    return Semantics(
      button: true,
      label: 'View cart, $items from ${cart.storeName ?? 'this store'}, '
          '${money(cart.subtotal)}',
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
          // The same Signal Glow the primary button carries, because this is
          // the primary action of a browsing screen. Light scheme only —
          // `primaryGlow` is null in dark, where it would read as smear.
          boxShadow: glow == null
              ? null
              : [
                  BoxShadow(
                    color: glow,
                    blurRadius: 22,
                    offset: const Offset(0, 10),
                  ),
                ],
        ),
        child: Material(
          color: soma.primary,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
          child: InkWell(
            borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
            onTap: onTap,
            // A minimum rather than a fixed height: at 200% system font a
            // pinned 56 clips its own label, and the font size is the user's
            // decision, not the bar's.
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 56),
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: 20,
                  vertical: 10,
                ),
                child: stacked
                    ? Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Text(
                                  items,
                                  style: context.text.button
                                      .copyWith(color: soma.onPrimary),
                                ),
                                const SizedBox(height: 2),
                                // No maxLines and no ellipsis: the amount
                                // wraps rather than disappears.
                                Text(
                                  'View cart · ${money(cart.subtotal)}',
                                  style: context.text.button
                                      .copyWith(color: soma.onPrimary),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(width: 8),
                          Icon(Icons.arrow_forward,
                              color: soma.onPrimary, size: 20),
                        ],
                      )
                    : Row(
                        children: [
                          // Both labels flex, so a long store's long total
                          // pushes the count into an ellipsis instead of off
                          // the screen. The total is the half worth keeping,
                          // hence 2:3.
                          Expanded(
                            flex: 2,
                            child: Text(
                              items,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: context.text.button
                                  .copyWith(color: soma.onPrimary),
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            flex: 3,
                            child: Text(
                              'View cart · ${money(cart.subtotal)}',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              textAlign: TextAlign.right,
                              style: context.text.button
                                  .copyWith(color: soma.onPrimary),
                            ),
                          ),
                          const SizedBox(width: 8),
                          Icon(Icons.arrow_forward,
                              color: soma.onPrimary, size: 20),
                        ],
                      ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
