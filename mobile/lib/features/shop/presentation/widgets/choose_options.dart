import 'package:flutter/material.dart';

import '../../../../core/theme/palette.dart';
import '../../../../core/theme/spacing.dart';
import '../../../../core/theme/typography.dart';
import '../../../../shared/utils/money.dart';
import '../../../../shared/widgets/primary_button.dart';
import '../../domain/entities.dart';

/// Asks which one — the sheet a customer sees when an item comes in portions,
/// sizes or colours. Returns the chosen variant, or null if they backed out.
///
/// This exists because the catalog row can no longer answer the question by
/// itself. An item with options has no single price and no single thing to
/// hand over, and the backend refuses an order line that doesn't name a
/// variant — so "Add" has to mean "choose", and the choosing has to happen
/// somewhere. A sheet keeps it on the store screen, one tap deep, with the
/// catalog still behind it.
Future<ItemVariant?> chooseOptions(BuildContext context, StoreItem item) {
  return showModalBottomSheet<ItemVariant>(
    context: context,
    isScrollControlled: true,
    builder: (_) => _ChooseOptionsSheet(item: item),
  );
}

/// The axes to offer, as the seller ordered them.
///
/// Declared options are filtered down to values some live variant actually
/// carries: a seller who deletes one row of the matrix leaves the value behind
/// in `attribute_selection`, and offering it would be offering a dead end.
/// When nothing is declared at all, the variants are asked instead — which is
/// also what makes this work for a matrix built before the option was named.
List<ItemOption> optionsToOffer(StoreItem item) {
  final live = item.sellableVariants;
  final declared = <ItemOption>[];
  for (final option in item.options) {
    final values = [
      for (final value in option.values)
        if (live.any((v) => v.optionValues[option.name] == value)) value,
    ];
    if (values.isNotEmpty) {
      declared.add(ItemOption(name: option.name, values: values));
    }
  }
  if (declared.isNotEmpty) return declared;

  final derived = <String, List<String>>{};
  for (final variant in live) {
    variant.optionValues.forEach((name, value) {
      final values = derived.putIfAbsent(name, () => <String>[]);
      if (!values.contains(value)) values.add(value);
    });
  }
  return [
    for (final entry in derived.entries)
      ItemOption(name: entry.key, values: entry.value),
  ];
}

class _ChooseOptionsSheet extends StatefulWidget {
  const _ChooseOptionsSheet({required this.item});

  final StoreItem item;

  @override
  State<_ChooseOptionsSheet> createState() => _ChooseOptionsSheetState();
}

class _ChooseOptionsSheetState extends State<_ChooseOptionsSheet> {
  late final List<ItemOption> _options = optionsToOffer(widget.item);
  final Map<String, String> _choices = {};

  @override
  void initState() {
    super.initState();
    // An option with one value isn't a question. Answering it for the customer
    // means a shirt that only comes in black opens with black already picked
    // and the button live, rather than demanding a tap that has one outcome.
    for (final option in _options) {
      if (option.values.length == 1) _choices[option.name] = option.values.first;
    }
  }

  /// The live variants consistent with a partial set of choices.
  List<ItemVariant> _matching(Map<String, String> partial) => [
        for (final variant in widget.item.sellableVariants)
          if (partial.entries.every(
            (e) => variant.optionValues[e.key] == e.value,
          ))
            variant,
      ];

  bool _possible(Map<String, String> partial) => _matching(partial).isNotEmpty;

  /// Whether a value is genuinely out of stock — as opposed to merely
  /// contradicting an earlier choice.
  ///
  /// The distinction matters because the two want opposite treatment and the
  /// first version conflated them: a combination the seller never priced was
  /// being struck through as "sold out" *and* disabled, which killed the very
  /// tap that [_pick] relies on to let the contradicted choice go. Once
  /// Family/black didn't exist, Family was unreachable for anyone who had
  /// picked black — the dead end this design exists to avoid.
  ///
  /// So: judge the value against the current choices when that combination
  /// exists, and on its own when it doesn't.
  bool _soldOut(String option, String value) {
    final withChoices = _matching({..._choices, option: value});
    final candidates =
        withChoices.isEmpty ? _matching({option: value}) : withChoices;
    return candidates.every((variant) => !variant.inStock);
  }

  /// Pick a value, giving way on the choices it contradicts.
  ///
  /// The alternative was to grey out combinations the seller never priced,
  /// which strands a customer who picked Family first and then wants the one
  /// colour it doesn't come in: every remaining chip is dead and nothing says
  /// which earlier tap to undo. Here the newest tap always wins and the
  /// conflicting older ones are released.
  void _pick(String option, String value) {
    var next = {..._choices, option: value};
    while (!_possible(next) && next.length > 1) {
      next.remove(next.keys.firstWhere((key) => key != option));
    }
    setState(() {
      _choices
        ..clear()
        ..addAll(next);
    });
  }

  ItemVariant? get _chosen => _choices.length == _options.length
      ? widget.item.variantFor(_choices)
      : null;

  @override
  Widget build(BuildContext context) {
    final variant = _chosen;
    final ready = variant != null && variant.inStock;

    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(22, 20, 22, 20),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(widget.item.name, style: context.text.titleM),
              const SizedBox(height: 2),
              Text(
                // Before a choice is made there is a range, not a price, and
                // quoting the cheapest as if it were the price is how a
                // customer ends up surprised at checkout.
                variant != null
                    ? money(variant.price)
                    : widget.item.priceVaries
                        ? 'From ${money(widget.item.displayPrice)}'
                        : money(widget.item.displayPrice),
                style: context.text.h3,
              ),
              const SizedBox(height: 16),
              for (final option in _options) ...[
                Text(option.name, style: context.text.label),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final value in option.values)
                      _ValueChip(
                        label: value,
                        option: option.name,
                        selected: _choices[option.name] == value,
                        soldOut: _soldOut(option.name, value),
                        onTap: () => _pick(option.name, value),
                      ),
                  ],
                ),
                const SizedBox(height: 16),
              ],
              if (variant != null && variant.isLow && variant.inStock) ...[
                Text(
                  'Only ${variant.stock} left.',
                  style: context.text.caption
                      .copyWith(color: context.soma.danger),
                ),
                const SizedBox(height: 12),
              ],
              PrimaryButton(
                label: ready
                    ? 'Add to cart · ${money(variant.price)}'
                    : variant != null
                        ? 'Sold out'
                        : 'Choose an option',
                onPressed: ready ? () => Navigator.of(context).pop(variant) : null,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// One value. Sold-out is struck through as well as dimmed, so the state
/// survives both a colourblind reader and a phone screen in the sun.
class _ValueChip extends StatelessWidget {
  const _ValueChip({
    required this.label,
    required this.option,
    required this.selected,
    required this.soldOut,
    required this.onTap,
  });

  final String label;
  final String option;
  final bool selected;
  final bool soldOut;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final border = selected ? context.soma.primary : context.soma.border;
    return Semantics(
      button: true,
      selected: selected,
      enabled: !soldOut,
      label: soldOut ? '$option $label, sold out' : '$option $label',
      excludeSemantics: true,
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        onTap: soldOut ? null : onTap,
        child: Container(
          constraints: const BoxConstraints(minHeight: SomaSpacing.minTapTarget),
          padding: const EdgeInsets.symmetric(horizontal: 16),
          alignment: Alignment.center,
          decoration: BoxDecoration(
            color: selected ? context.soma.primaryTint : null,
            borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
            border: Border.all(color: border, width: selected ? 1.5 : 1),
          ),
          child: Text(
            label,
            style: context.text.label.copyWith(
              color: soldOut
                  ? context.soma.textMuted
                  : selected
                      ? context.soma.primary
                      : null,
              decoration: soldOut ? TextDecoration.lineThrough : null,
            ),
          ),
        ),
      ),
    );
  }
}
