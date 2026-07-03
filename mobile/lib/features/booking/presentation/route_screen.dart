import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/place_tile.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../../shared/widgets/soma_map.dart';
import '../domain/booking_draft.dart';
import '../domain/entities.dart';
import 'booking_controller.dart';

/// Screen 05 — choose pickup and destination via place search.
class RouteScreen extends ConsumerStatefulWidget {
  const RouteScreen({super.key});

  @override
  ConsumerState<RouteScreen> createState() => _RouteScreenState();
}

class _RouteScreenState extends ConsumerState<RouteScreen> {
  final _controller = TextEditingController();
  Timer? _debounce;
  bool _editingPickup = false; // default to editing the destination
  bool _resolving = false;
  List<PlaceSuggestion> _results = const [];

  @override
  void initState() {
    super.initState();
    _search('');
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _controller.dispose();
    super.dispose();
  }

  /// Waits for a pause in typing before hitting the places API.
  void _onQueryChanged(String query) {
    setState(() {}); // reflect empty/non-empty query in the map preview
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 350), () => _search(query));
  }

  Future<void> _search(String query) async {
    try {
      final results = await ref
          .read(bookingControllerProvider.notifier)
          .search(query);
      if (mounted && _controller.text.trim() == query.trim()) {
        setState(() => _results = results);
      }
    } catch (_) {
      /* ignore transient search errors */
    }
  }

  Future<void> _select(PlaceSuggestion suggestion) async {
    setState(() => _resolving = true);
    try {
      final notifier = ref.read(bookingControllerProvider.notifier);
      if (_editingPickup) {
        await notifier.setPickup(suggestion);
        setState(() => _editingPickup = false);
      } else {
        await notifier.setDropoff(suggestion);
      }
      _controller.clear();
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(asApiException(error).message)));
      }
    } finally {
      if (mounted) setState(() => _resolving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final draft = ref.watch(bookingControllerProvider);

    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(22, 6, 22, 22),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const SomaBackButton(),
                  const SizedBox(width: 14),
                  Text('Set route', style: SomaText.h3),
                ],
              ),
              const SizedBox(height: 18),
              Container(
                decoration: BoxDecoration(
                  color: SomaColors.bgSofter,
                  borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
                ),
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Column(
                  children: [
                    _RouteRow(
                      dotColor: SomaColors.primary,
                      isSquare: false,
                      label: 'Pickup',
                      value: draft.pickup?.address ?? 'Choose pickup',
                      active: _editingPickup,
                      onTap: () => setState(() => _editingPickup = true),
                    ),
                    const Divider(height: 1, color: SomaColors.border),
                    _RouteRow(
                      dotColor: SomaColors.ink,
                      isSquare: true,
                      label: 'Destination',
                      value: draft.dropoff?.address ?? 'Where to?',
                      active: !_editingPickup,
                      onTap: () => setState(() => _editingPickup = false),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              SizedBox(
                height: SomaSpacing.fieldHeight,
                child: TextField(
                  controller: _controller,
                  autofocus: true,
                  onChanged: _onQueryChanged,
                  style: SomaText.label,
                  textAlignVertical: TextAlignVertical.center,
                  decoration: InputDecoration(
                    hintText: _editingPickup
                        ? 'Search pickup…'
                        : 'Search destination…',
                    prefixIcon: const Icon(
                      Icons.search,
                      color: SomaColors.textSecondary,
                    ),
                    contentPadding: const EdgeInsets.symmetric(horizontal: 12),
                    enabledBorder: _border(SomaColors.border),
                    focusedBorder: _border(SomaColors.primary),
                  ),
                ),
              ),
              const SizedBox(height: 6),
              Expanded(child: _buildResultsArea(draft)),
              const SizedBox(height: 12),
              PrimaryButton(
                label: 'Confirm destination',
                onPressed: draft.hasRoute
                    ? () => context.push('/book/package')
                    : null,
              ),
            ],
          ),
        ),
      ),
    );
  }

  /// Search results while typing; a live map preview of the chosen route once
  /// the query is cleared and at least one point is set.
  Widget _buildResultsArea(BookingDraft draft) {
    if (_resolving) {
      return const Center(
        child: CircularProgressIndicator(color: SomaColors.primary),
      );
    }

    final showMap = _controller.text.trim().isEmpty &&
        (draft.pickup != null || draft.dropoff != null);
    if (showMap) {
      return ClipRRect(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        child: SomaMap(
          pickup: draft.pickup != null
              ? LatLng(draft.pickup!.lat, draft.pickup!.lng)
              : null,
          dropoff: draft.dropoff != null
              ? LatLng(draft.dropoff!.lat, draft.dropoff!.lng)
              : null,
        ),
      );
    }

    return ListView.separated(
      itemCount: _results.length,
      separatorBuilder: (_, __) =>
          const Divider(height: 1, color: SomaColors.divider),
      itemBuilder: (_, i) => PlaceTile(
        title: _results[i].title,
        subtitle: _results[i].subtitle,
        onTap: () => _select(_results[i]),
      ),
    );
  }

  OutlineInputBorder _border(Color color) => OutlineInputBorder(
    borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
    borderSide: BorderSide(color: color, width: 1.5),
  );
}

class _RouteRow extends StatelessWidget {
  const _RouteRow({
    required this.dotColor,
    required this.isSquare,
    required this.label,
    required this.value,
    required this.active,
    required this.onTap,
  });

  final Color dotColor;
  final bool isSquare;
  final String label;
  final String value;
  final bool active;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      child: SizedBox(
        height: 56,
        child: Row(
          children: [
            Container(
              width: 11,
              height: 11,
              decoration: BoxDecoration(
                color: dotColor,
                shape: isSquare ? BoxShape.rectangle : BoxShape.circle,
                borderRadius: isSquare ? BorderRadius.circular(2) : null,
              ),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Text(
                value,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: SomaText.label.copyWith(
                  color: active ? SomaColors.ink : SomaColors.textSecondary,
                ),
              ),
            ),
            Text(label, style: SomaText.caption),
          ],
        ),
      ),
    );
  }
}
