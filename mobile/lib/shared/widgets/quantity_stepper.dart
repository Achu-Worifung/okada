import 'package:flutter/material.dart';

import '../../core/theme/spacing.dart';
import '../../core/theme/typography.dart';
import '../../core/theme/palette.dart';

/// The −/count/+ control for a cart line.
///
/// One component, because there were two: the catalog row and the cart row had
/// byte-identical steppers differing only in whether the count box was 22 or
/// 24 wide. Both were also 28 dp tall, against Material's 48 dp floor and this
/// project's own ≥44 px commitment — on the highest-frequency control in the
/// shop, held one-handed, outdoors.
///
/// The fix separates paint from hit area: the tinted chip stays the compact
/// size the design wants, and each glyph carries a 48 dp target around it. A
/// touch target is not obliged to be visible.
class QuantityStepper extends StatelessWidget {
  const QuantityStepper({
    super.key,
    required this.quantity,
    required this.itemName,
    required this.onAdd,
    required this.onRemove,
  });

  final int quantity;

  /// Used only for the screen-reader labels. Two adjacent unnamed buttons is
  /// what TalkBack announced before, which is indistinguishable from noise.
  final String itemName;

  final VoidCallback onAdd;
  final VoidCallback onRemove;

  /// Material's minimum touch target. The chip drawn inside it is smaller.
  static const double _target = 48;

  @override
  Widget build(BuildContext context) {
    // At one, the minus button empties the line rather than decrementing it,
    // so it says so — in the glyph and in the label. A user should be able to
    // see the difference between "one fewer" and "gone".
    final removesLine = quantity <= 1;
    return Container(
      decoration: BoxDecoration(
        color: context.soma.primaryTint,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        border: Border.all(color: context.soma.primary, width: 1.5),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          _StepButton(
            icon: removesLine ? Icons.delete_outline : Icons.remove,
            semanticLabel: removesLine
                ? 'Remove $itemName from your cart'
                : 'One fewer $itemName',
            onTap: onRemove,
          ),
          _Count(quantity: quantity),
          _StepButton(
            icon: Icons.add,
            semanticLabel: 'One more $itemName',
            onTap: onAdd,
          ),
        ],
      ),
    );
  }
}

class _StepButton extends StatelessWidget {
  const _StepButton({
    required this.icon,
    required this.semanticLabel,
    required this.onTap,
  });

  final IconData icon;
  final String semanticLabel;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: semanticLabel,
      excludeSemantics: true,
      child: InkWell(
        customBorder: const CircleBorder(),
        onTap: onTap,
        child: SizedBox(
          width: QuantityStepper._target,
          height: QuantityStepper._target,
          child: Icon(icon, size: 20, color: context.soma.primary),
        ),
      ),
    );
  }
}

/// The count itself, which changes often enough to be worth animating: the
/// number swapping between two frames reads as a redraw, while a short rise
/// reads as *your tap did that*. 140 ms, cut to nothing under Remove
/// animations.
class _Count extends StatelessWidget {
  const _Count({required this.quantity});

  final int quantity;

  @override
  Widget build(BuildContext context) {
    final instant = MediaQuery.disableAnimationsOf(context);
    // A minimum, not a fixed width: a two-digit count at a large system font
    // outgrows 24 dp and would wrap to two lines inside a fixed box.
    return ConstrainedBox(
      constraints: const BoxConstraints(minWidth: 24),
      child: AnimatedSwitcher(
        duration: Duration(milliseconds: instant ? 0 : 140),
        switchInCurve: const Cubic(0.25, 1, 0.5, 1), // ease-out-quart
        transitionBuilder: (child, animation) => FadeTransition(
          opacity: animation,
          child: instant
              ? child
              : SlideTransition(
                  position: Tween<Offset>(
                    begin: const Offset(0, 0.35),
                    end: Offset.zero,
                  ).animate(animation),
                  child: child,
                ),
        ),
        child: Text(
          '$quantity',
          key: ValueKey(quantity),
          textAlign: TextAlign.center,
          style: context.text.labelBold,
        ),
      ),
    );
  }
}

/// The catalog's "not in the cart yet" affordance, sized to the same 48 dp
/// target as the stepper it turns into so the row doesn't resize on first tap.
class AddToCartButton extends StatelessWidget {
  const AddToCartButton({
    super.key,
    required this.itemName,
    required this.onTap,
    this.label = 'Add',
  });

  final String itemName;
  final VoidCallback onTap;

  /// "Add", or "Choose" for an item that comes in more than one thing — where
  /// the tap opens the option sheet rather than putting anything in the cart.
  /// Naming that honestly is the difference between a button that works and a
  /// button that appears not to.
  final String label;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: label == 'Add'
          ? 'Add $itemName to your cart'
          : 'Choose options for $itemName',
      excludeSemantics: true,
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        onTap: onTap,
        child: Container(
          height: QuantityStepper._target,
          padding: const EdgeInsets.symmetric(horizontal: 18),
          alignment: Alignment.center,
          decoration: BoxDecoration(
            color: context.soma.primaryTint,
            borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
            border: Border.all(color: context.soma.primary, width: 1.5),
          ),
          child: Text(
            label,
            style: context.text.labelBold.copyWith(color: context.soma.primary),
          ),
        ),
      ),
    );
  }
}
