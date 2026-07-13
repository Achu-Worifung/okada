import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/providers/providers.dart';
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

/// Screen 05 — set pickup and destination. Each row is its own search field;
/// the focused one drives the suggestions below. Pickup can be set to the
/// device's current location in one tap.
class RouteScreen extends ConsumerStatefulWidget {
  const RouteScreen({super.key});

  @override
  ConsumerState<RouteScreen> createState() => _RouteScreenState();
}

class _RouteScreenState extends ConsumerState<RouteScreen> {
  final _pickupCtrl = TextEditingController();
  final _destCtrl = TextEditingController();
  final _pickupFocus = FocusNode();
  final _destFocus = FocusNode();

  Timer? _debounce;
  bool _resolving = false;
  List<PlaceSuggestion> _results = const [];

  @override
  void initState() {
    super.initState();
    // Restore any addresses already chosen (e.g. when stepping back).
    final draft = ref.read(bookingControllerProvider);
    if (draft.pickup != null) _pickupCtrl.text = draft.pickup!.address;
    if (draft.stagingDropoff != null) _destCtrl.text = draft.stagingDropoff!.address;

    _pickupFocus.addListener(_handleFocusChange);
    _destFocus.addListener(_handleFocusChange);

    // Start on the destination — pickup is often "current location".
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _destFocus.requestFocus();
    });
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _pickupCtrl.dispose();
    _destCtrl.dispose();
    _pickupFocus.dispose();
    _destFocus.dispose();
    super.dispose();
  }

  bool get _pickupActive => _pickupFocus.hasFocus;
  bool get _anyFieldFocused => _pickupFocus.hasFocus || _destFocus.hasFocus;

  void _handleFocusChange() {
    if (!mounted) return;
    setState(() {});
    if (_pickupFocus.hasFocus) {
      _search(_pickupCtrl.text);
    } else if (_destFocus.hasFocus) {
      _search(_destCtrl.text);
    }
  }

  void _onQueryChanged(String query) {
    setState(() {}); // reflect the clear button + results/map toggle
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 350), () => _search(query));
  }

  Future<void> _search(String query) async {
    try {
      final results = await ref
          .read(bookingControllerProvider.notifier)
          .search(query);
      if (mounted) setState(() => _results = results);
    } catch (_) {
      /* ignore transient search errors */
    }
  }

  Future<void> _select(PlaceSuggestion suggestion) async {
    final pickupWasActive = _pickupActive;
    setState(() => _resolving = true);
    try {
      final notifier = ref.read(bookingControllerProvider.notifier);
      if (pickupWasActive) {
        await notifier.setPickup(suggestion);
        _pickupCtrl.text =
            ref.read(bookingControllerProvider).pickup?.address ??
                suggestion.title;
        if (mounted) _destFocus.requestFocus();
      } else {
        await notifier.setStagingDropoff(suggestion);
        _destCtrl.text =
            ref.read(bookingControllerProvider).stagingDropoff?.address ??
                suggestion.title;
        if (mounted) FocusScope.of(context).unfocus();
      }
      if (mounted) setState(() => _results = const []);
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

  Future<void> _useCurrentLocation() async {
    setState(() => _resolving = true);
    try {
      final here = await ref.read(locationServiceProvider).currentLocation();
      if (here == null) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(
              content: Text(
                "Couldn't get your location. Turn on location access and try again.",
              ),
            ),
          );
        }
        return;
      }
      ref.read(bookingControllerProvider.notifier).setPickupPlace(
            GeoPlace(
              address: 'Current location',
              lat: here.latitude,
              lng: here.longitude,
            ),
          );
      _pickupCtrl.text = 'Current location';
      if (mounted) _destFocus.requestFocus();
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
                  Text(
                    draft.packages.isEmpty ? 'Set route' : 'Add another stop',
                    style: SomaText.h3,
                  ),
                ],
              ),
              const SizedBox(height: 18),
              _RouteInputs(
                pickupController: _pickupCtrl,
                destController: _destCtrl,
                pickupFocus: _pickupFocus,
                destFocus: _destFocus,
                onChanged: _onQueryChanged,
                onClear: (isPickup) {
                  (isPickup ? _pickupCtrl : _destCtrl).clear();
                  _onQueryChanged('');
                },
              ),
              const SizedBox(height: 12),
              Expanded(child: _buildBody(draft)),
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

  Widget _buildBody(BookingDraft draft) {
    if (_resolving) {
      return const Center(
        child: CircularProgressIndicator(color: SomaColors.primary),
      );
    }

    // A focused field means the user is choosing a place — show suggestions
    // (and the current-location shortcut when setting pickup).
    if (_anyFieldFocused) {
      return ListView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        children: [
          if (_pickupActive) ...[
            _CurrentLocationTile(onTap: _useCurrentLocation),
            const Divider(height: 1, color: SomaColors.divider),
          ],
          for (var i = 0; i < _results.length; i++) ...[
            PlaceTile(
              title: _results[i].title,
              subtitle: _results[i].subtitle,
              onTap: () => _select(_results[i]),
            ),
            if (i != _results.length - 1)
              const Divider(height: 1, color: SomaColors.divider),
          ],
        ],
      );
    }

    // Nothing focused: preview the chosen route on the map.
    if (draft.hasRoute) {
      return ClipRRect(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        child: SomaMap(
          pickup: LatLng(draft.pickup!.lat, draft.pickup!.lng),
          dropoff: LatLng(draft.stagingDropoff!.lat, draft.stagingDropoff!.lng),
        ),
      );
    }

    return const SizedBox.shrink();
  }
}

/// The stacked pickup + destination inputs, each its own tappable search field.
class _RouteInputs extends StatelessWidget {
  const _RouteInputs({
    required this.pickupController,
    required this.destController,
    required this.pickupFocus,
    required this.destFocus,
    required this.onChanged,
    required this.onClear,
  });

  final TextEditingController pickupController;
  final TextEditingController destController;
  final FocusNode pickupFocus;
  final FocusNode destFocus;
  final ValueChanged<String> onChanged;
  final void Function(bool isPickup) onClear;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: SomaColors.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      ),
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Column(
        children: [
          _InputRow(
            dotColor: SomaColors.primary,
            isSquare: false,
            hint: 'Pickup location',
            controller: pickupController,
            focusNode: pickupFocus,
            onChanged: onChanged,
            onClear: () => onClear(true),
          ),
          const Divider(height: 1, color: SomaColors.border),
          _InputRow(
            dotColor: SomaColors.ink,
            isSquare: true,
            hint: 'Where to?',
            controller: destController,
            focusNode: destFocus,
            onChanged: onChanged,
            onClear: () => onClear(false),
          ),
        ],
      ),
    );
  }
}

class _InputRow extends StatelessWidget {
  const _InputRow({
    required this.dotColor,
    required this.isSquare,
    required this.hint,
    required this.controller,
    required this.focusNode,
    required this.onChanged,
    required this.onClear,
  });

  final Color dotColor;
  final bool isSquare;
  final String hint;
  final TextEditingController controller;
  final FocusNode focusNode;
  final ValueChanged<String> onChanged;
  final VoidCallback onClear;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 58,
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
            child: TextField(
              controller: controller,
              focusNode: focusNode,
              onChanged: onChanged,
              textAlignVertical: TextAlignVertical.center,
              style: SomaText.label,
              decoration: InputDecoration(
                isCollapsed: true,
                border: InputBorder.none,
                hintText: hint,
                hintStyle: SomaText.label.copyWith(color: SomaColors.textMuted),
              ),
            ),
          ),
          if (focusNode.hasFocus && controller.text.isNotEmpty)
            GestureDetector(
              onTap: onClear,
              behavior: HitTestBehavior.opaque,
              child: const Padding(
                padding: EdgeInsets.only(left: 8),
                child: Icon(
                  Icons.close_rounded,
                  size: 18,
                  color: SomaColors.textMuted,
                ),
              ),
            ),
        ],
      ),
    );
  }
}

/// One-tap shortcut to set pickup to the device's current location.
class _CurrentLocationTile extends StatelessWidget {
  const _CurrentLocationTile({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 4),
        child: Row(
          children: [
            Container(
              width: 38,
              height: 38,
              decoration: const BoxDecoration(
                color: SomaColors.primaryTint,
                shape: BoxShape.circle,
              ),
              child: const Icon(
                Icons.my_location,
                size: 18,
                color: SomaColors.primary,
              ),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Use current location', style: SomaText.label),
                  const SizedBox(height: 2),
                  Text('Set pickup to where you are', style: SomaText.caption),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
