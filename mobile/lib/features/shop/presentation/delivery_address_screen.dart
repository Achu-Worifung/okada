import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/app_text_field.dart';
import '../../../shared/widgets/place_tile.dart';
import '../../../shared/widgets/search_error.dart';
import '../../../shared/widgets/screen_header.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/booking_controller.dart';

/// Screen: choose where a shop order is delivered.
///
/// Checkout used to take the device's GPS fix and nothing else. The typed
/// "Delivery address" was passed through as a display string and never
/// geocoded, so the rider was routed to wherever the customer was standing
/// when they tapped — ordering to home while at work, or to a relative's
/// house, quietly delivered to the wrong place. Meanwhile the booking flow
/// three routes away has had place search since the beginning.
///
/// So this is deliberately the booking search, not a new one: same
/// `/places/autocomplete`, same 350 ms debounce, same [PlaceTile] rows, same
/// in-list [SearchError] with the retry on the message. Current location stays
/// as the one-tap default at the top, because it is still the common case —
/// it just isn't the only one any more.
///
/// Pops with the chosen [GeoPlace]; pops with nothing if the user backs out.
class DeliveryAddressScreen extends ConsumerStatefulWidget {
  const DeliveryAddressScreen({super.key});

  @override
  ConsumerState<DeliveryAddressScreen> createState() =>
      _DeliveryAddressScreenState();
}

class _DeliveryAddressScreenState extends ConsumerState<DeliveryAddressScreen> {
  final _controller = TextEditingController();
  Timer? _debounce;

  List<PlaceSuggestion> _results = const [];
  String _query = '';
  String? _searchError;
  bool _resolving = false;
  bool _locating = false;

  @override
  void dispose() {
    _debounce?.cancel();
    _controller.dispose();
    super.dispose();
  }

  void _onChanged(String query) {
    _debounce?.cancel();
    if (query.trim().isEmpty) {
      setState(() {
        _results = const [];
        _searchError = null;
        _query = '';
      });
      return;
    }
    _debounce = Timer(const Duration(milliseconds: 350), () => _search(query));
  }

  Future<void> _search(String query) async {
    _query = query;
    try {
      final results =
          await ref.read(bookingControllerProvider.notifier).search(query);
      if (!mounted || query != _query) return;
      setState(() {
        _results = results;
        _searchError = null;
      });
    } catch (error) {
      if (!mounted || query != _query) return;
      // Reported in the list, where the results they're waiting for would be —
      // a swallowed search error looks exactly like "nothing matches", and the
      // user retypes their own address until they give up.
      setState(() {
        _results = const [];
        _searchError = asApiException(error).message;
      });
    }
  }

  Future<void> _select(PlaceSuggestion suggestion) async {
    setState(() => _resolving = true);
    try {
      final place = await ref.read(placesApiProvider).resolve(suggestion.placeId);
      if (mounted) context.pop(place);
    } catch (error) {
      if (mounted) {
        setState(() {
          _resolving = false;
          _searchError = asApiException(error).message;
        });
      }
    }
  }

  Future<void> _useCurrentLocation() async {
    setState(() => _locating = true);
    try {
      final here = await ref.read(locationServiceProvider).currentLocation();
      if (!mounted) return;
      if (here == null) {
        setState(() {
          _locating = false;
          _searchError = "We couldn't get your location. Turn on location "
              'access, or search for the address instead.';
        });
        return;
      }
      context.pop(
        GeoPlace(
          address: 'Current location',
          lat: here.latitude,
          lng: here.longitude,
        ),
      );
    } catch (_) {
      if (mounted) setState(() => _locating = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final gutter = somaGutter(context);
    final busy = _resolving || _locating;

    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const ScreenHeader(title: 'Deliver to'),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, 0, gutter, 12),
              child: AppTextField(
                controller: _controller,
                autofocus: true,
                hintText: 'Search an address or landmark',
                onChanged: _onChanged,
                prefix: Padding(
                  padding: const EdgeInsets.only(left: 14, right: 8),
                  child: Icon(
                    Icons.search,
                    size: 20,
                    color: context.soma.textSecondary,
                  ),
                ),
              ),
            ),
            if (busy)
              LinearProgressIndicator(
                minHeight: 2,
                color: context.soma.primary,
                backgroundColor: context.soma.divider,
              ),
            Expanded(
              child: ListView(
                padding: EdgeInsets.fromLTRB(gutter, 4, gutter, 24),
                keyboardDismissBehavior:
                    ScrollViewKeyboardDismissBehavior.onDrag,
                children: [
                  if (_query.isEmpty)
                    PlaceTile(
                      icon: Icons.my_location,
                      title: 'Use my current location',
                      subtitle: 'Deliver to where I am now',
                      onTap: busy ? null : _useCurrentLocation,
                    ),
                  if (_searchError != null)
                    SearchError(
                      message: _searchError!,
                      onRetry: () => _query.isEmpty
                          ? _useCurrentLocation()
                          : _search(_query),
                    ),
                  for (final suggestion in _results)
                    PlaceTile(
                      title: suggestion.title,
                      subtitle: suggestion.subtitle,
                      onTap: busy ? null : () => _select(suggestion),
                    ),
                  if (_query.isNotEmpty &&
                      _results.isEmpty &&
                      _searchError == null &&
                      !busy)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 24),
                      child: Text(
                        'No places match "${_controller.text.trim()}". Try a '
                        'nearby landmark or a street name.',
                        style: context.text.caption,
                        textAlign: TextAlign.center,
                      ),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
