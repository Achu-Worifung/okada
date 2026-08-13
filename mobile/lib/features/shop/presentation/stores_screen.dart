import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/skeleton.dart';
import '../../../shared/widgets/screen_header.dart';
import '../domain/entities.dart';
import 'shop_controller.dart';
import 'widgets/shop_image.dart';

/// Screen: browse the stores a customer can order from.
class StoresScreen extends ConsumerWidget {
  const StoresScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final stores = ref.watch(storesProvider);

    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ScreenHeader(
              title: 'Shop',
              trailing: TextButton(
                onPressed: () => context.push('/shop/orders'),
                child: Text(
                  'My orders',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.labelBold
                      .copyWith(color: context.soma.primary),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 0, 22, 12),
              child: InkWell(
                borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                onTap: () => context.push('/shop/search'),
                child: Container(
                  height: 48,
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  decoration: BoxDecoration(
                    color: context.soma.surfaceRaised,
                    borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                  ),
                  child: Row(
                    children: [
                      Icon(Icons.search, color: context.soma.textSlate),
                      const SizedBox(width: 10),
                      // Expanded: the placeholder is the longest string on the
                      // screen, and at 200% font it is wider than the phone.
                      Expanded(
                        child: Text(
                          'Search food, groceries, anything…',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: context.text.body
                              .copyWith(color: context.soma.textMuted),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            Expanded(
              child: stores.when(
                loading: () => const SkeletonCards(),
                error: (e, _) => _ErrorState(
                  message: asApiException(e).message,
                  onRetry: () => ref.invalidate(storesProvider),
                ),
                data: (list) => list.isEmpty
                    ? const _EmptyState()
                    : RefreshIndicator(
                        onRefresh: () => ref.refresh(storesProvider.future),
                        color: context.soma.primary,
                        child: ListView.separated(
                          padding: const EdgeInsets.fromLTRB(22, 8, 22, 24),
                          itemCount: list.length,
                          separatorBuilder: (_, __) => const SizedBox(height: 14),
                          itemBuilder: (_, i) => _StoreCard(store: list[i]),
                        ),
                      ),
              ),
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
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      onTap: () => context.push('/shop/store/${store.id}'),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: context.soma.surface,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
          border: Border.all(color: context.soma.border, width: 1.5),
        ),
        child: Row(
          children: [
            ShopImage(url: store.logoUrl, width: 48, height: 48),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    store.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.label,
                  ),
                  const SizedBox(height: 2),
                  Text(
                    store.description?.isNotEmpty == true
                        ? store.description!
                        : (store.address ?? 'Tap to browse items'),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.caption,
                  ),
                  if (store.ratingCount > 0) ...[
                    const SizedBox(height: 4),
                    Row(
                      children: [
                        Icon(Icons.star_rounded,
                            size: 14, color: context.soma.primary),
                        const SizedBox(width: 3),
                        Flexible(
                          child: Text(
                            '${store.ratingAvg.toStringAsFixed(1)} · ${store.ratingCount}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: context.text.caption,
                          ),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
            Icon(Icons.chevron_right, color: context.soma.textMuted),
          ],
        ),
      ),
    );
  }
}

class _EmptyState extends StatelessWidget {
  const _EmptyState();

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.storefront_outlined,
                size: 44, color: context.soma.textMuted),
            const SizedBox(height: 14),
            Text('No stores open yet',
                style: context.text.titleM, textAlign: TextAlign.center),
            const SizedBox(height: 6),
            Text(
              'Check back soon — sellers are setting up their shops.',
              style: context.text.caption,
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }
}

class _ErrorState extends StatelessWidget {
  const _ErrorState({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.cloud_off_rounded,
                size: 40, color: context.soma.textMuted),
            const SizedBox(height: 12),
            Text(message, style: context.text.body, textAlign: TextAlign.center),
            const SizedBox(height: 14),
            TextButton(
              onPressed: onRetry,
              child: Text('Try again',
                  style: context.text.labelBold
                      .copyWith(color: context.soma.primary)),
            ),
          ],
        ),
      ),
    );
  }
}
