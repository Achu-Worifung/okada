import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/remote_thumb.dart';
import '../../../shared/widgets/skeleton.dart';
import '../../../shared/widgets/screen_header.dart';
import '../../../shared/widgets/state_view.dart';
import '../domain/entities.dart';
import 'cart_bar.dart';
import 'shop_controller.dart';

/// Screen: browse the stores a customer can order from.
class StoresScreen extends ConsumerWidget {
  const StoresScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final stores = ref.watch(storesProvider);
    final cart = ref.watch(cartControllerProvider);
    final gutter = somaGutter(context);

    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ScreenHeader(
              title: 'Shop',
              trailing: TextButton(
                onPressed: () => context.push('/shop/orders'),
                style: TextButton.styleFrom(minimumSize: const Size(64, 48)),
                child: Text(
                  'My orders',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.labelBold
                      .copyWith(color: context.soma.primary),
                ),
              ),
            ),
            Expanded(
              child: stores.when(
                loading: () => const SkeletonCards(),
                error: (e, _) => ErrorRetry(
                  message: asApiException(e).message,
                  onRetry: () => ref.invalidate(storesProvider),
                ),
                data: (list) => RefreshIndicator(
                  onRefresh: () => ref.refresh(storesProvider.future),
                  color: context.soma.primary,
                  child: list.isEmpty
                      ? const EmptyState(
                          icon: Icons.storefront_outlined,
                          title: 'No stores open yet',
                          body: 'Sellers near you are still setting up. Pull '
                              'down to check again — or send a package in the '
                              'meantime.',
                        )
                      : ListView.separated(
                          padding: EdgeInsets.fromLTRB(gutter, 8, gutter, 24),
                          itemCount: list.length,
                          separatorBuilder: (_, __) =>
                              const SizedBox(height: 14),
                          itemBuilder: (_, i) => _StoreCard(store: list[i]),
                        ),
                ),
              ),
            ),
            // The cart followed the user out of the store it was filled in and
            // then vanished, leaving no way back to it except remembering
            // which store they were in. It belongs wherever they are in the
            // shop.
            CartBar(
              cart: cart,
              onTap: () => context.push('/shop/cart'),
            ),
          ],
        ),
      ),
    );
  }
}

class _StoreCard extends StatelessWidget {
  const _StoreCard({required this.store});

  final Store store;

  @override
  Widget build(BuildContext context) {
    // `is_open` and `is_deliverable` came off the wire and were rendered
    // nowhere, so a store that closed between the list loading and the tap
    // gave no signal at all. The list endpoint filters to open stores, which
    // makes this a race rather than a common case — and a race the user should
    // still be able to see.
    final closed = !store.isOpen || !store.isDeliverable;
    final subtitle = store.description?.isNotEmpty == true
        ? store.description!
        : (store.address ?? 'Tap to browse what they sell');

    return Semantics(
      button: true,
      label: closed
          ? '${store.name}, closed. $subtitle'
          : '${store.name}. $subtitle',
      excludeSemantics: true,
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        onTap: () => context.push('/shop/store/${store.id}'),
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: context.soma.surface,
            borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
            border: Border.all(color: context.soma.border, width: 1.5),
          ),
          child: Row(
            children: [
              Opacity(
                opacity: closed ? 0.5 : 1,
                child: RemoteThumb(
                  path: store.logoPath,
                  fallbackIcon: Icons.storefront_outlined,
                  size: 52,
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Flexible(
                          child: Text(
                            store.name,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: context.text.label,
                          ),
                        ),
                        if (closed) ...[
                          const SizedBox(width: 8),
                          // Flexible too: at a large system font the chip's
                          // own label is wide enough to push a long store
                          // name out of the card if it refuses to give.
                          const Flexible(child: _ClosedChip()),
                        ],
                      ],
                    ),
                    const SizedBox(height: 3),
                    Text(
                      subtitle,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.text.caption,
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Icon(Icons.chevron_right, color: context.soma.textMuted),
            ],
          ),
        ),
      ),
    );
  }
}

/// Neutral, not red: a closed shop is not an error, and Danger is scoped to
/// destructive actions and failures.
class _ClosedChip extends StatelessWidget {
  const _ClosedChip();

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(
          color: context.soma.surfaceRaised,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusPill),
        ),
        child: Text(
          'Closed',
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: context.text.small.copyWith(fontWeight: FontWeight.w700),
        ),
      );
}
