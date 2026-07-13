import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/app_text_field.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../domain/booking_draft.dart';
import '../domain/entities.dart';
import 'booking_controller.dart';

/// Screen 06 — package size, contents and recipient. A sender can queue
/// several items onto one okada trip: each item gets its own drop-off (set on
/// the route screen) and is added here into a running cart before the trip
/// moves on to schedule/pay.
class PackageScreen extends ConsumerStatefulWidget {
  const PackageScreen({super.key});

  @override
  ConsumerState<PackageScreen> createState() => _PackageScreenState();
}

class _PackageScreenState extends ConsumerState<PackageScreen> {
  PackageSize _size = PackageSize.small;
  final _contents = TextEditingController();
  final _recipientName = TextEditingController();
  final _recipientPhone = TextEditingController();

  @override
  void dispose() {
    _contents.dispose();
    _recipientName.dispose();
    _recipientPhone.dispose();
    super.dispose();
  }

  bool get _valid =>
      _recipientName.text.trim().isNotEmpty &&
      _recipientPhone.text.trim().length >= 9;

  void _addItem() {
    ref
        .read(bookingControllerProvider.notifier)
        .addPackage(
          size: _size,
          description: _contents.text.trim().isEmpty
              ? null
              : _contents.text.trim(),
          recipientName: _recipientName.text.trim(),
          recipientPhone:
              '+233${_recipientPhone.text.replaceAll(RegExp(r'\D'), '')}',
        );
    setState(() {
      _size = PackageSize.small;
      _contents.clear();
      _recipientName.clear();
      _recipientPhone.clear();
    });
  }

  void _addAnotherStop() => context.push('/book/route');

  void _continue() => context.push('/book/schedule');

  @override
  Widget build(BuildContext context) {
    final draft = ref.watch(bookingControllerProvider);
    final composing = draft.stagingDropoff != null;

    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 6, 22, 0),
              child: Row(
                children: [
                  const SomaBackButton(),
                  const SizedBox(width: 14),
                  Text('Package details', style: SomaText.h3),
                ],
              ),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(22, 20, 22, 16),
                children: [
                  if (draft.packages.isNotEmpty) ...[
                    Text(
                      '${draft.packages.length} '
                      '${draft.packages.length == 1 ? 'item' : 'items'} on this trip',
                      style: SomaText.labelBold,
                    ),
                    const SizedBox(height: 10),
                    for (var i = 0; i < draft.packages.length; i++)
                      _CartItemTile(
                        package: draft.packages[i],
                        onRemove: () => ref
                            .read(bookingControllerProvider.notifier)
                            .removePackageAt(i),
                      ),
                    const SizedBox(height: 22),
                  ],
                  if (composing) ...[
                    if (draft.packages.isNotEmpty)
                      Text('New item', style: SomaText.labelBold)
                    else
                      const SizedBox.shrink(),
                    if (draft.packages.isNotEmpty) const SizedBox(height: 10),
                    _DropoffChip(address: draft.stagingDropoff!.address),
                    const SizedBox(height: 18),
                    Text('Size', style: SomaText.labelBold),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        for (final size in PackageSize.values) ...[
                          Expanded(
                            child: _SizeOption(
                              size: size,
                              selected: _size == size,
                              onTap: () => setState(() => _size = size),
                            ),
                          ),
                          if (size != PackageSize.large)
                            const SizedBox(width: 10),
                        ],
                      ],
                    ),
                    const SizedBox(height: 24),
                    Text('What are you sending?', style: SomaText.labelBold),
                    const SizedBox(height: 10),
                    AppTextField(
                      controller: _contents,
                      hintText: 'e.g. Documents and a phone charger',
                      maxLines: 2,
                    ),
                    const SizedBox(height: 22),
                    Text("Who's receiving it?", style: SomaText.labelBold),
                    const SizedBox(height: 10),
                    AppTextField(
                      controller: _recipientName,
                      hintText: 'Recipient name',
                      onChanged: (_) => setState(() {}),
                    ),
                    const SizedBox(height: 10),
                    AppTextField(
                      controller: _recipientPhone,
                      hintText: '20 987 6543',
                      keyboardType: TextInputType.phone,
                      onChanged: (_) => setState(() {}),
                      prefix: Padding(
                        padding: const EdgeInsets.only(left: 16, right: 8),
                        child: Text(
                          '+233',
                          style: SomaText.label.copyWith(
                            color: SomaColors.textSecondary,
                          ),
                        ),
                      ),
                    ),
                  ],
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 0, 22, 16),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (composing) ...[
                    if (!_valid) ...[
                      Text(
                        "Add the recipient's name and phone number to continue.",
                        textAlign: TextAlign.center,
                        style: SomaText.caption,
                      ),
                      const SizedBox(height: 10),
                    ],
                    PrimaryButton(
                      label: 'Add item to trip',
                      trailingArrow: true,
                      onPressed: _valid ? _addItem : null,
                    ),
                  ] else ...[
                    OutlinedButton(
                      onPressed: _addAnotherStop,
                      style: OutlinedButton.styleFrom(
                        minimumSize: const Size.fromHeight(56),
                        side: const BorderSide(
                          color: SomaColors.border,
                          width: 1.5,
                        ),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(
                            SomaSpacing.radiusButton,
                          ),
                        ),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          const Icon(
                            Icons.add_rounded,
                            color: SomaColors.textSecondary,
                            size: 20,
                          ),
                          const SizedBox(width: 6),
                          Text(
                            'Add another stop',
                            style: SomaText.label.copyWith(
                              color: SomaColors.textSecondary,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 10),
                    PrimaryButton(
                      label: draft.packages.length == 1
                          ? 'Continue'
                          : 'Continue with ${draft.packages.length} items',
                      trailingArrow: true,
                      onPressed: draft.hasPackageDetails ? _continue : null,
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Read-only header naming the drop-off the item being composed is going to
/// (chosen on the route screen just before this one).
class _DropoffChip extends StatelessWidget {
  const _DropoffChip({required this.address});

  final String address;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: SomaColors.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Row(
        children: [
          Container(
            width: 11,
            height: 11,
            decoration: BoxDecoration(
              color: SomaColors.ink,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Delivering to', style: SomaText.caption),
                Text(
                  address,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: SomaText.label,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// One row in the running cart of items already added to this trip.
class _CartItemTile extends StatelessWidget {
  const _CartItemTile({required this.package, required this.onRemove});

  final PackageDraft package;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: SomaColors.surface,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        border: Border.all(color: SomaColors.border, width: 1.5),
      ),
      child: Row(
        children: [
          Container(
            width: 38,
            height: 38,
            decoration: const BoxDecoration(
              color: SomaColors.bgSoft,
              shape: BoxShape.circle,
            ),
            child: Icon(
              switch (package.packageSize) {
                PackageSize.small => Icons.description_outlined,
                PackageSize.medium => Icons.inbox_outlined,
                PackageSize.large => Icons.inventory_2_outlined,
              },
              size: 18,
              color: SomaColors.textSlate,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  package.dropoff.address,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: SomaText.label,
                ),
                const SizedBox(height: 2),
                Text(
                  '${package.packageSize.label} · to ${package.recipientName}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: SomaText.caption,
                ),
              ],
            ),
          ),
          Semantics(
            button: true,
            label: 'Remove this item',
            child: InkWell(
              borderRadius: BorderRadius.circular(999),
              onTap: onRemove,
              child: const Padding(
                padding: EdgeInsets.all(6),
                child: Icon(
                  Icons.close_rounded,
                  size: 18,
                  color: SomaColors.textMuted,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _SizeOption extends StatelessWidget {
  const _SizeOption({
    required this.size,
    required this.selected,
    required this.onTap,
  });

  final PackageSize size;
  final bool selected;
  final VoidCallback onTap;

  static const _icons = {
    PackageSize.small: Icons.description_outlined,
    PackageSize.medium: Icons.inbox_outlined,
    PackageSize.large: Icons.inventory_2_outlined,
  };

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      selected: selected,
      label: '${size.label} package',
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 6),
          decoration: BoxDecoration(
            color: selected ? SomaColors.primaryTint : SomaColors.surface,
            borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
            border: Border.all(
              color: selected ? SomaColors.primary : SomaColors.border,
              width: 1.5,
            ),
          ),
          child: Column(
            children: [
              // Check glyph on select — a non-colour cue so the choice reads for
              // colour-blind users, matching the schedule/payment selectors.
              Icon(
                selected ? Icons.check_circle : _icons[size],
                size: 26,
                color: selected ? SomaColors.primary : SomaColors.textSecondary,
              ),
              const SizedBox(height: 6),
              Text(
                size.label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: SomaText.caption.copyWith(
                  color: SomaColors.ink,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                size.hint,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: SomaText.small,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
