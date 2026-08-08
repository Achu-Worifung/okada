import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/place_tile.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../../shared/widgets/soma_map.dart';
import '../domain/booking_draft.dart';
import '../domain/entities.dart';
import 'booking_controller.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/error_snack.dart';
import '../../../shared/widgets/search_error.dart';
import '../../../shared/widgets/skeleton.dart';

/// Which search row the suggestion list belongs to.
enum _Field { pickup, destination }

/// Screen 05 — set pickup and destination. Each row is its own search field;
/// the active one drives the suggestions below. Pickup can be set to the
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

  /// The query the on-screen results belong to. Searches are fired off a
  /// debounce and answered out of order, so a slow response for an old query
  /// would otherwise overwrite a newer, better one.
  String _query = '';

  /// The message from the last failed search, cleared by the next one that
  /// succeeds. Null while search is healthy.
  String? _searchError;

  /// The row the suggestions belong to, and whether to show them at all.
  ///
  /// Deliberately NOT derived from [FocusNode.hasFocus]: on the web, clicking a
  /// suggestion blurs the text field on mouse-DOWN, so a focus-driven list
  /// unmounts before the tap completes and the row can never be picked. Focus
  /// only ever sets this; it takes an explicit selection to clear it.
  _Field? _active;

  @override
  void initState() {
    super.initState();
    // Restore any addresses already chosen (e.g. when stepping back).
    final draft = ref.read(bookingControllerProvider);
    if (draft.pickup != null) _pickupCtrl.text = draft.pickup!.address;
    if (draft.dropoff != null) _destCtrl.text = draft.dropoff!.address;

    _pickupFocus.addListener(_handleFocusChange);
    _destFocus.addListener(_handleFocusChange);

    // Start on the pickup — choose where the package leaves from first, then
    // selecting it auto-advances focus to the destination.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _pickupFocus.requestFocus();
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

  bool get _pickupActive => _active == _Field.pickup;

  void _handleFocusChange() {
    if (!mounted) return;
    // Gaining focus switches rows; losing it is ignored, so that clicking a
    // suggestion (which blurs the field first on web) doesn't tear the list
    // down mid-tap.
    setState(() {
      if (_pickupFocus.hasFocus) {
        _active = _Field.pickup;
      } else if (_destFocus.hasFocus) {
        _active = _Field.destination;
      }
    });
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
    _query = query;
    try {
      final results = await ref
          .read(bookingControllerProvider.notifier)
          .search(query);
      if (!mounted || query != _query) return;
      setState(() {
        _results = results;
        _searchError = null;
      });
    } catch (error) {
      if (!mounted || query != _query) return;
      // Reported in the list rather than a snack: the sender is mid-type, and
      // the failure belongs where the results they're waiting for would be.
      setState(() {
        _results = const [];
        _searchError = asApiException(error).message;
      });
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
        // Move on to the destination — the next thing they have to fill in.
        // requestFocus fires _handleFocusChange, which sets _active and
        // searches; setting _active here too keeps the list up on web, where
        // focus may not survive the click.
        if (mounted) {
          setState(() => _active = _Field.destination);
          _destFocus.requestFocus();
        }
      } else {
        await notifier.setDropoff(suggestion);
        _destCtrl.text =
            ref.read(bookingControllerProvider).dropoff?.address ??
                suggestion.title;
        // Both ends are set: drop the list and show the route on the map.
        if (mounted) {
          setState(() => _active = null);
          FocusScope.of(context).unfocus();
        }
      }
      if (mounted) setState(() => _results = const []);
    } catch (error) {
      if (mounted) {
        showErrorSnack(context, error);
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
      if (mounted) {
        setState(() => _active = _Field.destination);
        _destFocus.requestFocus();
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
                  Text('Set route', style: context.text.h3),
                ],
              ),
              const SizedBox(height: 18),
              _RouteInputs(
                pickupController: _pickupCtrl,
                destController: _destCtrl,
                pickupFocus: _pickupFocus,
                destFocus: _destFocus,
                active: _active,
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
      return const SkeletonRows(count: 5, leadingSize: 34);
    }

    // An active field means the user is choosing a place — show suggestions
    // (and the current-location shortcut when setting pickup).
    if (_active != null) {
      return ListView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        children: [
          if (_pickupActive) ...[
            _CurrentLocationTile(onTap: _useCurrentLocation),
            Divider(height: 1, color: context.soma.divider),
          ],
          if (_searchError != null)
            SearchError(
              message: _searchError!,
              onRetry: () => _search(_query),
            ),
          for (var i = 0; i < _results.length; i++) ...[
            PlaceTile(
              title: _results[i].title,
              subtitle: _results[i].subtitle,
              onTap: () => _select(_results[i]),
            ),
            if (i != _results.length - 1)
              Divider(height: 1, color: context.soma.divider),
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
          dropoff: LatLng(draft.dropoff!.lat, draft.dropoff!.lng),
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
    required this.active,
    required this.onChanged,
    required this.onClear,
  });

  final TextEditingController pickupController;
  final TextEditingController destController;
  final FocusNode pickupFocus;
  final FocusNode destFocus;
  final _Field? active;
  final ValueChanged<String> onChanged;
  final void Function(bool isPickup) onClear;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      ),
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Column(
        children: [
          _InputRow(
            dotColor: context.soma.primary,
            isSquare: false,
            hint: 'Pickup location',
            controller: pickupController,
            focusNode: pickupFocus,
            isActive: active == _Field.pickup,
            onChanged: onChanged,
            onClear: () => onClear(true),
          ),
          Divider(height: 1, color: context.soma.border),
          _InputRow(
            dotColor: context.soma.ink,
            isSquare: true,
            hint: 'Where to?',
            controller: destController,
            focusNode: destFocus,
            isActive: active == _Field.destination,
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
    required this.isActive,
    required this.onChanged,
    required this.onClear,
  });

  final Color dotColor;
  final bool isSquare;
  final String hint;
  final TextEditingController controller;
  final FocusNode focusNode;

  /// Whether this is the row being searched. Not `focusNode.hasFocus`: the
  /// clear button would otherwise unmount on mouse-down and swallow its click.
  final bool isActive;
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
              style: context.text.label,
              decoration: InputDecoration(
                isCollapsed: true,
                border: InputBorder.none,
                hintText: hint,
                hintStyle: context.text.label.copyWith(color: context.soma.textMuted),
              ),
            ),
          ),
          if (isActive && controller.text.isNotEmpty)
            GestureDetector(
              onTap: onClear,
              behavior: HitTestBehavior.opaque,
              child: Padding(
                padding: EdgeInsets.only(left: 8),
                child: Icon(
                  Icons.close_rounded,
                  size: 18,
                  color: context.soma.textMuted,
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
              decoration: BoxDecoration(
                color: context.soma.primaryTint,
                shape: BoxShape.circle,
              ),
              child: Icon(
                Icons.my_location,
                size: 18,
                color: context.soma.primary,
              ),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Use current location', style: context.text.label),
                  const SizedBox(height: 2),
                  Text('Set pickup to where you are', style: context.text.caption),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
