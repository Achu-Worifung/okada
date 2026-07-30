import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../domain/split_estimate.dart';
import 'booking_controller.dart';
import '../../../core/theme/palette.dart';

/// Optional step after package details — add more drop-offs (recipients) to the
/// same pickup. Divergent drops are flagged as a multi-rider order; the backend
/// makes the final call at checkout.
class StopsScreen extends ConsumerWidget {
  const StopsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final draft = ref.watch(bookingControllerProvider);
    final drops = draft.additionalDrops;
    final riders = estimateRiderCount(
      draft.pickup?.lat ?? 0,
      draft.pickup?.lng ?? 0,
      draft.allDropPoints,
    );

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
                  Text('Drop-offs', style: context.text.h3),
                ],
              ),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(22, 20, 22, 16),
                children: [
                  Text(
                    'Send to more than one place? Add each recipient below.',
                    style: context.text.body,
                  ),
                  const SizedBox(height: 16),
                  // The primary drop from the previous step is stop 1.
                  _DropRow(
                    index: 1,
                    title: draft.recipientName ?? 'Recipient',
                    subtitle: draft.dropoff?.address ?? '',
                  ),
                  for (var i = 0; i < drops.length; i++)
                    _DropRow(
                      index: i + 2,
                      title: drops[i].recipientName,
                      subtitle: drops[i].place.address,
                      onRemove: () =>
                          ref.read(bookingControllerProvider.notifier).removeDrop(i),
                    ),
                  const SizedBox(height: 10),
                  _AddDropButton(
                    onTap: () => context.push('/book/stops/add'),
                  ),
                  if (draft.isMultiDrop) ...[
                    const SizedBox(height: 18),
                    _SplitNotice(riders: riders),
                  ],
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 0, 22, 16),
              child: PrimaryButton(
                label: 'Continue',
                trailingArrow: true,
                onPressed: () => context.push('/book/schedule'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _DropRow extends StatelessWidget {
  const _DropRow({
    required this.index,
    required this.title,
    required this.subtitle,
    this.onRemove,
  });

  final int index;
  final String title;
  final String subtitle;
  final VoidCallback? onRemove;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: context.soma.surface,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
          border: Border.all(color: context.soma.border, width: 1.5),
        ),
        child: Row(
          children: [
            Container(
              width: 26,
              height: 26,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                color: context.soma.primaryTint,
                shape: BoxShape.circle,
              ),
              child: Text(
                '$index',
                style: context.text.small.copyWith(
                  // Text on Signal Tint takes Tint Ink, not the primary — a
                  // darker shade of the fill's own hue (the Darker-Hue Rule).
                  color: context.soma.primaryTextOnTint,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, maxLines: 1, overflow: TextOverflow.ellipsis, style: context.text.label),
                  const SizedBox(height: 2),
                  Text(
                    subtitle,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.caption,
                  ),
                ],
              ),
            ),
            if (onRemove != null)
              IconButton(
                onPressed: onRemove,
                icon: Icon(Icons.close_rounded, size: 18, color: context.soma.textMuted),
                tooltip: 'Remove drop-off',
              ),
          ],
        ),
      ),
    );
  }
}

class _AddDropButton extends StatelessWidget {
  const _AddDropButton({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 16, horizontal: 14),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
          border: Border.all(color: context.soma.primaryTintBorder, width: 1.5),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.add_rounded, size: 20, color: context.soma.primary),
            const SizedBox(width: 8),
            Text(
              'Add another drop-off',
              style: context.text.label.copyWith(color: context.soma.primary),
            ),
          ],
        ),
      ),
    );
  }
}

/// Tells the sender when their drops span directions and will go out as
/// multiple riders.
class _SplitNotice extends StatelessWidget {
  const _SplitNotice({required this.riders});

  final int riders;

  @override
  Widget build(BuildContext context) {
    final split = riders > 1;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            split ? Icons.call_split_rounded : Icons.route_rounded,
            size: 20,
            color: context.soma.primary,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              split
                  ? 'These drop-offs head different ways, so your order will go '
                      'out as $riders separate riders.'
                  : 'All drop-offs are along one route — a single rider will '
                      'deliver them in turn.',
              style: context.text.caption,
            ),
          ),
        ],
      ),
    );
  }
}
