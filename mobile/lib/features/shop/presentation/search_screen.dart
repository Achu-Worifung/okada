import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/palette.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../domain/categories.dart';
import '../domain/entities.dart';
import 'shop_controller.dart';
import 'widgets/shop_image.dart';
import '../../../shared/utils/money.dart';

/// Search items across every open store, optionally filtered by category. With
/// no query it shows a cross-store feed so browsing works without typing.
class SearchScreen extends ConsumerStatefulWidget {
  const SearchScreen({super.key});

  @override
  ConsumerState<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends ConsumerState<SearchScreen> {
  final _controller = TextEditingController();
  Timer? _debounce;
  String _query = '';
  String? _category;
  Future<List<SearchItem>>? _results;

  @override
  void initState() {
    super.initState();
    _run();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _controller.dispose();
    super.dispose();
  }

  void _onChanged(String value) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 300), () {
      setState(() => _query = value.trim());
      _run();
    });
  }

  void _run() {
    final api = ref.read(shopApiProvider);
    setState(() {
      _results = _query.isEmpty
          ? api.itemFeed(category: _category)
          : api.searchItems(_query, category: _category);
    });
  }

  void _pickCategory(String? value) {
    setState(() => _category = value);
    _run();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 6, 22, 10),
              child: Row(
                children: [
                  const SomaBackButton(fallbackRoute: '/shop'),
                  const SizedBox(width: 14),
                  Text('Search', style: context.text.h3),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 0, 22, 12),
              child: TextField(
                controller: _controller,
                onChanged: _onChanged,
                autofocus: true,
                textInputAction: TextInputAction.search,
                decoration: InputDecoration(
                  hintText: 'Search food, groceries, anything…',
                  prefixIcon: const Icon(Icons.search),
                  filled: true,
                  fillColor: context.soma.surfaceRaised,
                  border: OutlineInputBorder(
                    borderRadius:
                        BorderRadius.circular(SomaSpacing.radiusField),
                    borderSide: BorderSide.none,
                  ),
                ),
              ),
            ),
            SizedBox(
              height: 40,
              child: ListView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 22),
                children: [
                  _CategoryChip(
                    label: 'All',
                    selected: _category == null,
                    onTap: () => _pickCategory(null),
                  ),
                  for (final c in shopCategories)
                    _CategoryChip(
                      label: c.label,
                      selected: _category == c.value,
                      onTap: () => _pickCategory(c.value),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 8),
            Expanded(
              child: FutureBuilder<List<SearchItem>>(
                future: _results,
                builder: (context, snapshot) {
                  if (snapshot.connectionState == ConnectionState.waiting) {
                    return const Center(child: CircularProgressIndicator());
                  }
                  if (snapshot.hasError) {
                    return Center(
                      child: Padding(
                        padding: const EdgeInsets.all(32),
                        child: Text(asApiException(snapshot.error!).message,
                            style: context.text.body,
                            textAlign: TextAlign.center),
                      ),
                    );
                  }
                  final items = snapshot.data ?? [];
                  if (items.isEmpty) {
                    return Center(
                      child: Text(
                        _query.isEmpty
                            ? 'Nothing to show yet.'
                            : 'No matches for "$_query".',
                        style: context.text.caption,
                      ),
                    );
                  }
                  return ListView.separated(
                    padding: const EdgeInsets.fromLTRB(22, 4, 22, 24),
                    itemCount: items.length,
                    separatorBuilder: (_, __) =>
                        Divider(height: 18, color: context.soma.border),
                    itemBuilder: (_, i) => _ResultRow(item: items[i]),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _CategoryChip extends StatelessWidget {
  const _CategoryChip({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          decoration: BoxDecoration(
            color: selected ? context.soma.primaryTint : context.soma.surface,
            borderRadius: BorderRadius.circular(20),
            border: Border.all(
              color: selected ? context.soma.primary : context.soma.border,
              width: 1.5,
            ),
          ),
          child: Text(
            label,
            style: context.text.labelBold.copyWith(
              color: selected ? context.soma.primary : context.soma.ink,
            ),
          ),
        ),
      ),
    );
  }
}

class _ResultRow extends StatelessWidget {
  const _ResultRow({required this.item});

  final SearchItem item;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      onTap: () => context.push('/shop/store/${item.storeId}'),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Row(
          children: [
            ShopImage(
              url: item.photoUrl,
              width: 52,
              height: 52,
              icon: Icons.restaurant_menu,
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(item.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.text.label),
                  const SizedBox(height: 2),
                  Text(item.storeName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.text.caption),
                ],
              ),
            ),
            const SizedBox(width: 12),
            Text(
              item.priceVaries ? 'From ${money(item.price)}' : money(item.price),
              style: context.text.labelBold,
            ),
          ],
        ),
      ),
    );
  }
}
