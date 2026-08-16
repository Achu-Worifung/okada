import 'dart:math';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../core/location/maps_loader.dart';
import '../../core/providers/providers.dart';
import '../../features/booking/presentation/booking_controller.dart';
import '../../core/theme/map_style.dart';
import '../../core/theme/palette.dart';
import 'map_marker_icons.dart';

/// Part of [SomaMap]'s own API — callers say what a point *is*, and never reach
/// for the marker artwork directly.
export 'map_marker_icons.dart' show SomaMapMark;

/// One shaded box on the map, and how strongly to shade it.
///
/// Deliberately geometry-and-a-number, not a domain type: the map is handed
/// bounds and an intensity the same way it's handed `nearbyRiders` as bare
/// `LatLng`s. What the shading *means* — busy areas, this hour — is the caller's
/// business, and keeping it there is what stops the map growing a demand model.
class MapHeatCell {
  const MapHeatCell({required this.bounds, required this.intensity});

  final LatLngBounds bounds;

  /// 0 (barely there) to 1 (the busiest cell on screen).
  final double intensity;

  /// Identifies the polygon across rebuilds, so a refresh redraws in place
  /// rather than tearing every box down and building it again.
  String get id =>
      '${bounds.southwest.latitude},${bounds.southwest.longitude},'
      '${bounds.northeast.latitude},${bounds.northeast.longitude}';
}

/// Real map rendered with the Google Maps SDK (key supplied via `MAP_SDK_API`).
/// Shows the user's live location (blue dot) and optional pickup/dropoff pins,
/// fitting the camera to the route when both are set.
class SomaMap extends ConsumerStatefulWidget {
  const SomaMap({
    super.key,
    this.pickup,
    this.dropoff,
    this.center,
    this.route,
    this.riderProgress,
    this.riderLocation,
    this.nearbyRiders = const {},
    this.heatCells = const [],
    this.stores = const {},
    this.onStoreTap,
    this.interactive = true,
    this.showOriginMarker = true,
    this.destinationMark = SomaMapMark.destination,
    this.recenterPadding = const EdgeInsets.all(16),
  });

  /// Accra — default center before any point is chosen or a location is read.
  static const accra = LatLng(5.6037, -0.1870);

  final LatLng? pickup;
  final LatLng? dropoff;
  final LatLng? center;

  /// Whether to pin the origin ([pickup]). False on the rider's leg to the
  /// pickup, where the origin is the rider themselves — already the blue dot.
  final bool showOriginMarker;

  /// What the [dropoff] point *is* on this leg. A drop-off takes the pin; the
  /// rider's leg to the pickup overrides it to [SomaMapMark.origin], so the
  /// pickup keeps the same mark it has everywhere else in the app.
  final SomaMapMark destinationMark;

  /// Where the recenter control sits, inset from the map's top-right corner
  /// inside the safe area. Screens that already own that corner (a
  /// notification bell, a mode pill) push it down past their own row.
  final EdgeInsets recenterPadding;

  /// An explicit route polyline to draw instead of the pickup→dropoff line the
  /// map fetches itself. Live navigation supplies this: it's the road route from
  /// the rider's *current* position to their target, recomputed on a wrong turn,
  /// so the drawn line follows the recalculated path rather than the original
  /// pickup→dropoff route. Null falls back to the internally fetched route.
  final List<LatLng>? route;

  /// Ambient online riders to scatter on the map, keyed by a stable id so each
  /// marker glides to its next position instead of jumping. Empty hides them.
  final Map<String, LatLng> nearbyRiders;

  /// Boxes to shade, each with its own intensity — the rider's busy-areas
  /// overlay. Drawn as polygons, which the SDK paints *under* every marker, so
  /// rider dots and store pins stay readable on top. Empty hides the layer.
  final List<MapHeatCell> heatCells;

  /// Open stores to pin on the map, keyed by store id. Tapping a pin calls
  /// [onStoreTap] with that id. Empty hides them.
  final Map<String, LatLng> stores;

  /// Called with a store's id when its pin is tapped — the home map wires this
  /// to open the store's items.
  final void Function(String storeId)? onStoreTap;

  /// Rider position along the pickup→dropoff line as a fraction (0 = at pickup,
  /// 1 = at dropoff). Status-derived (the tracking channel carries lifecycle,
  /// not GPS), so it advances only when the real delivery status advances. Null
  /// hides the rider marker. Requires both [pickup] and [dropoff].
  final double? riderProgress;

  /// The assigned rider's real GPS position (from the tracking channel). When
  /// set it drives the rider marker directly, superseding [riderProgress]; the
  /// marker glides between successive positions. Null until the first GPS frame.
  final LatLng? riderLocation;

  final bool interactive;

  @override
  ConsumerState<SomaMap> createState() => _SomaMapState();
}

class _SomaMapState extends ConsumerState<SomaMap>
    with TickerProviderStateMixin {
  GoogleMapController? _controller;

  /// Latest fetched road route, cached so the map-created callback can frame it.
  List<LatLng>? _routePoints;

  /// Drives the rider marker smoothly between two status-derived positions when
  /// the delivery advances. One-shot per transition; idle in steady state.
  late final AnimationController _riderCtrl;

  /// Drives the nearby-rider markers between successive `/riders/nearby` polls.
  late final AnimationController _nearbyCtrl;
  Map<String, LatLng> _fromNearby = const {};
  Map<String, LatLng> _toNearby = const {};

  /// Drives the assigned rider's real-GPS marker between heartbeats.
  late final AnimationController _riderLocCtrl;
  LatLng? _fromRiderLoc;
  LatLng? _toRiderLoc;

  /// The painted marks, rendered once per scheme; null until they're ready.
  SomaMapIcons? _icons;

  @override
  void initState() {
    super.initState();
    _riderCtrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1200),
      value: widget.riderProgress ?? 0,
    );
    _nearbyCtrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
      value: 1,
    );
    _riderLocCtrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1000),
      value: 1,
    );
    _toNearby = Map.of(widget.nearbyRiders);
    _toRiderLoc = widget.riderLocation;
  }

  SomaPalette? _iconPalette;
  double? _iconPixelRatio;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // The marks are painted into bitmaps rather than read per frame, so they
    // have to be repainted when the scheme changes — and when the widget moves
    // to a display of a different density, which is the other way a handed-off
    // bitmap goes stale. This can't live in initState: reading an inherited
    // widget there is illegal, and until the palette moved into the theme this
    // call did exactly that.
    final palette = context.soma;
    final pixelRatio = MediaQuery.devicePixelRatioOf(context);
    if (palette != _iconPalette || pixelRatio != _iconPixelRatio) {
      _iconPalette = palette;
      _iconPixelRatio = pixelRatio;
      _paintIcons(palette, pixelRatio);
    }
  }

  Future<void> _paintIcons(SomaPalette palette, double pixelRatio) async {
    final icons = await SomaMapIcons.paint(palette, pixelRatio);
    // A scheme flipped mid-paint would otherwise land the outgoing set on the
    // incoming map.
    if (!mounted || palette != _iconPalette) return;
    setState(() => _icons = icons);
  }

  @override
  void dispose() {
    _riderCtrl.dispose();
    _nearbyCtrl.dispose();
    _riderLocCtrl.dispose();
    super.dispose();
  }

  List<LatLng> get _points => [
    if (widget.pickup != null) widget.pickup!,
    if (widget.dropoff != null) widget.dropoff!,
  ];

  LatLng get _initialTarget =>
      widget.center ?? (_points.isNotEmpty ? _points.first : SomaMap.accra);

  @override
  void didUpdateWidget(covariant SomaMap oldWidget) {
    super.didUpdateWidget(oldWidget);
    // Re-fit the camera when the route points change (e.g. the user picks a
    // pickup/dropoff on the route screen).
    if (oldWidget.pickup != widget.pickup ||
        oldWidget.dropoff != widget.dropoff) {
      final points = _points;
      if (points.length >= 2) _fitToPoints(points);
    }
    // Re-frame to the recalculated route when navigation hands us a new line
    // (a wrong turn triggered a reroute). Identity is stable between GPS ticks —
    // the list only changes on an actual reroute — so this won't fire per fix.
    if (widget.route != null &&
        !identical(oldWidget.route, widget.route) &&
        widget.route!.length >= 2) {
      _fitToPoints(widget.route!);
    }
    // Advance the rider marker to its new position when the status moves it.
    final target = widget.riderProgress;
    if (target != null && target != oldWidget.riderProgress) {
      final reduceMotion = MediaQuery.maybeOf(context)?.disableAnimations ?? false;
      if (reduceMotion) {
        _riderCtrl.value = target;
      } else {
        _riderCtrl.animateTo(target, curve: Curves.easeOutCubic);
      }
    }
    // Glide the assigned rider's marker from its last spot to the new GPS fix.
    if (widget.riderLocation != null &&
        widget.riderLocation != oldWidget.riderLocation) {
      _fromRiderLoc = _currentRiderLoc();
      _toRiderLoc = widget.riderLocation;
      final reduceMotion = MediaQuery.maybeOf(context)?.disableAnimations ?? false;
      if (reduceMotion) {
        _riderLocCtrl.value = 1;
      } else {
        _riderLocCtrl.forward(from: 0);
      }
    }
    // Glide nearby-rider markers from their current spots to the fresh poll.
    if (!_sameNearby(oldWidget.nearbyRiders, widget.nearbyRiders)) {
      _fromNearby = _currentNearbyPositions();
      _toNearby = Map.of(widget.nearbyRiders);
      final reduceMotion = MediaQuery.maybeOf(context)?.disableAnimations ?? false;
      if (reduceMotion) {
        _nearbyCtrl.value = 1;
      } else {
        _nearbyCtrl.forward(from: 0);
      }
    }
  }

  static bool _sameNearby(Map<String, LatLng> a, Map<String, LatLng> b) {
    if (a.length != b.length) return false;
    for (final entry in a.entries) {
      if (b[entry.key] != entry.value) return false;
    }
    return true;
  }

  /// The assigned rider marker's position at this instant of its glide.
  LatLng? _currentRiderLoc() {
    final to = _toRiderLoc;
    if (to == null) return null;
    return _lerpLatLng(_fromRiderLoc ?? to, to, _riderLocCtrl.value);
  }

  /// The nearby markers' positions at this instant of the glide, so a mid-flight
  /// poll continues from where they are rather than snapping back.
  Map<String, LatLng> _currentNearbyPositions() {
    final t = _nearbyCtrl.value;
    return {
      for (final e in _toNearby.entries)
        e.key: _lerpLatLng(_fromNearby[e.key] ?? e.value, e.value, t),
    };
  }

  /// The road route between pickup and dropoff, fetched from the backend. Null
  /// (→ straight-line fallback) until both points exist and the fetch resolves.
  /// Also re-frames the camera to the route bounds the moment it arrives.
  List<LatLng>? _watchRoute() {
    final p = widget.pickup;
    final d = widget.dropoff;
    if (p == null || d == null) return null;
    final query = (
      originLat: p.latitude,
      originLng: p.longitude,
      destLat: d.latitude,
      destLng: d.longitude,
    );
    ref.listen(routeProvider(query), (_, next) {
      final pts = next.maybeWhen(data: (v) => v, orElse: () => null);
      if (pts != null && pts.length >= 2) _fitToPoints(pts);
    });
    final pts =
        ref.watch(routeProvider(query)).maybeWhen(data: (v) => v, orElse: () => null);
    _routePoints = pts;
    return pts;
  }

  @override
  Widget build(BuildContext context) {
    // On web the SDK is injected at runtime from MAP_SDK_API; without it every
    // GoogleMap build throws, so show the reason once instead of a crash loop.
    if (!mapsSdkReady) return const _MapUnavailable();

    // An explicit navigation route wins over the internally fetched one. Cache
    // it so onMapCreated can frame it, mirroring what _watchRoute does.
    // Watched here (during build), not inside the AnimatedBuilder tick.
    final List<LatLng>? routePoints;
    if (widget.route != null) {
      routePoints = widget.route;
      _routePoints = widget.route;
    } else {
      routePoints = _watchRoute();
    }

    // Reading the theme here (not inside the builder) is what makes the tiles
    // follow a light/dark switch: it's the dependency that rebuilds this widget,
    // and the SDK re-applies the style when the option changes.
    final style = SomaMapStyle.forBrightness(Theme.of(context).brightness);

    return Stack(
      children: [
        // The map itself is only rebuilt while a marker is in motion; in steady
        // state the AnimatedBuilder sits idle and no marker churn occurs.
        Positioned.fill(
          child: AnimatedBuilder(
            animation: Listenable.merge([
              _riderCtrl,
              _nearbyCtrl,
              _riderLocCtrl,
            ]),
            builder: (context, _) => GoogleMap(
              initialCameraPosition: CameraPosition(
                target: _initialTarget,
                zoom: 14.5,
              ),
              style: style,
              onMapCreated: _onMapCreated,
              myLocationEnabled: true,
              // The SDK's own recenter button is a white circle it draws
              // itself — unstyleable, and on the dark map the brightest thing
              // on screen. Ours is below, in the app's own chrome.
              myLocationButtonEnabled: false,
              zoomControlsEnabled: false,
              compassEnabled: false,
              mapToolbarEnabled: false,
              tiltGesturesEnabled: false,
              rotateGesturesEnabled: false,
              zoomGesturesEnabled: widget.interactive,
              scrollGesturesEnabled: widget.interactive,
              markers: _markers,
              polygons: _heatPolygons,
              polylines: _polylinesFor(routePoints),
            ),
          ),
        ),
        // Outside the AnimatedBuilder: a marker mid-glide shouldn't rebuild it.
        if (widget.interactive)
          Positioned.fill(
            child: SafeArea(
              child: Align(
                alignment: Alignment.topRight,
                child: Padding(
                  padding: widget.recenterPadding,
                  child: _RecenterButton(
                    busy: _recentering,
                    onTap: _recenter,
                  ),
                ),
              ),
            ),
          ),
      ],
    );
  }

  /// True while the device location is being read — the tap has landed but the
  /// camera can't move yet, and a fix can take a second on a cold GPS.
  bool _recentering = false;

  Future<void> _recenter() async {
    if (_recentering) return;
    setState(() => _recentering = true);
    try {
      final here = await ref.read(locationServiceProvider).currentLocation();
      if (!mounted) return;
      if (here == null) {
        // Same words the booking flow uses when it can't read a location —
        // one failure, one sentence, everywhere.
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              "Couldn't get your location. Turn on location access and try again.",
            ),
          ),
        );
        return;
      }
      await _controller?.animateCamera(
        CameraUpdate.newLatLngZoom(here, 15.5),
      );
    } finally {
      if (mounted) setState(() => _recentering = false);
    }
  }

  Set<Marker> get _markers {
    // Nothing is drawn until the marks are painted — one frame on open. The
    // alternative is to fall back to the SDK's teardrops, which would flash a
    // red pin on a screen where red means something has gone wrong.
    final icons = _icons;
    if (icons == null) return const {};

    final points = _points;
    return {
      for (final entry in _toNearby.entries)
        Marker(
          markerId: MarkerId('nearby_${entry.key}'),
          position: _lerpLatLng(
            _fromNearby[entry.key] ?? entry.value,
            entry.value,
            _nearbyCtrl.value,
          ),
          anchor: const Offset(0.5, 0.5),
          flat: true,
          icon: icons.rider,
        ),
      for (final entry in widget.stores.entries)
        Marker(
          markerId: MarkerId('store_${entry.key}'),
          position: entry.value,
          anchor: SomaMapIcons.anchorOf(SomaMapMark.store),
          icon: icons.store,
          consumeTapEvents: widget.onStoreTap != null,
          onTap: widget.onStoreTap == null
              ? null
              : () => widget.onStoreTap!(entry.key),
        ),
      if (widget.pickup != null && widget.showOriginMarker)
        Marker(
          markerId: const MarkerId('pickup'),
          position: widget.pickup!,
          anchor: SomaMapIcons.anchorOf(SomaMapMark.origin),
          icon: icons.origin,
        ),
      if (widget.dropoff != null)
        Marker(
          markerId: const MarkerId('dropoff'),
          position: widget.dropoff!,
          anchor: SomaMapIcons.anchorOf(widget.destinationMark),
          icon: icons.of(widget.destinationMark),
        ),
      // Prefer the rider's real GPS position; fall back to the status-derived
      // point along the route until the first location frame arrives. Either
      // way it's the green pip: the assigned rider used to be a stock azure
      // teardrop, a hair off the sender's own blue dot on the same map.
      if (_toRiderLoc != null)
        Marker(
          markerId: const MarkerId('rider'),
          position: _currentRiderLoc()!,
          anchor: const Offset(0.5, 0.5),
          flat: true,
          icon: icons.rider,
        )
      else if (widget.riderProgress != null && points.length >= 2)
        Marker(
          markerId: const MarkerId('rider'),
          position: _lerpLatLng(
            widget.pickup!,
            widget.dropoff!,
            _riderCtrl.value,
          ),
          anchor: const Offset(0.5, 0.5),
          flat: true,
          icon: icons.rider,
        ),
    };
  }

  /// The busy-areas overlay: one translucent box per cell, opacity carrying the
  /// intensity.
  ///
  /// The alpha floor matters — a cell that made the cut is a place with real
  /// demand, and shading the quietest of them at zero would say "nothing here"
  /// about somewhere that simply isn't the busiest. No stroke: a grid of
  /// outlined boxes reads as a chart drawn over the city rather than as heat in
  /// it, and the borders are the loudest thing on the screen.
  Set<Polygon> get _heatPolygons {
    final palette = context.soma;
    return {
      for (final cell in widget.heatCells)
        Polygon(
          polygonId: PolygonId('heat_${cell.id}'),
          points: [
            cell.bounds.southwest,
            LatLng(cell.bounds.southwest.latitude, cell.bounds.northeast.longitude),
            cell.bounds.northeast,
            LatLng(cell.bounds.northeast.latitude, cell.bounds.southwest.longitude),
          ],
          strokeWidth: 0,
          fillColor: palette.primary.withValues(
            alpha: 0.12 + 0.30 * cell.intensity.clamp(0.0, 1.0),
          ),
        ),
    };
  }

  /// Draws the real road route when available, falling back to a straight line
  /// between the two endpoints while the route is loading or unavailable.
  Set<Polyline> _polylinesFor(List<LatLng>? routePoints) {
    final line = (routePoints != null && routePoints.length >= 2)
        ? routePoints
        : _points;
    return {
      if (line.length >= 2)
        Polyline(
          polylineId: const PolylineId('route'),
          points: line,
          width: 4,
          color: context.soma.primary,
        ),
    };
  }

  static LatLng _lerpLatLng(LatLng a, LatLng b, double t) => LatLng(
    a.latitude + (b.latitude - a.latitude) * t,
    a.longitude + (b.longitude - a.longitude) * t,
  );

  Future<void> _onMapCreated(GoogleMapController controller) async {
    _controller = controller;
    // A style the SDK rejects is dropped silently — the map just comes back
    // light, which looks like "dark mode wasn't done" rather than a typo. Say so
    // in debug; there's nothing to tell the user at runtime.
    assert(() {
      controller.getStyleError().then((error) {
        if (error != null) debugPrint('SomaMap: map style rejected — $error');
      });
      return true;
    }());
    // Prefer the full road route for framing; fall back to the endpoints.
    final route = _routePoints;
    final points = (route != null && route.length >= 2) ? route : _points;
    if (points.length >= 2) {
      await _fitToPoints(points);
    } else if (widget.center == null && widget.pickup == null) {
      // Full-screen map with no route yet: center on the user's location.
      final here = await ref.read(locationServiceProvider).currentLocation();
      if (here != null && mounted) {
        await controller.animateCamera(CameraUpdate.newLatLngZoom(here, 15));
      }
    }
  }

  Future<void> _fitToPoints(List<LatLng> points) async {
    await _controller?.animateCamera(
      CameraUpdate.newLatLngBounds(_boundsFor(points), 56),
    );
  }

  LatLngBounds _boundsFor(List<LatLng> points) {
    final lats = points.map((p) => p.latitude);
    final lngs = points.map((p) => p.longitude);
    return LatLngBounds(
      southwest: LatLng(lats.reduce(min), lngs.reduce(min)),
      northeast: LatLng(lats.reduce(max), lngs.reduce(max)),
    );
  }
}

/// Puts the map back on the user — the app's own version of the control the SDK
/// draws for itself, in the app's own chrome so it follows the scheme.
///
/// Deliberately the same object as the tracking screen's close button: solid
/// surface, hairline border, 12px radius, one soft lift. The two are the only
/// controls that ever float over a map, and two floating controls that don't
/// match are one of them being wrong.
class _RecenterButton extends StatelessWidget {
  const _RecenterButton({required this.busy, required this.onTap});

  final bool busy;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final palette = context.soma;
    return Semantics(
      button: true,
      label: 'Recenter the map on my location',
      child: Material(
        color: palette.surface,
        elevation: 2,
        shadowColor: Colors.black26,
        // As on the close button: the shadow is what lifts this off the map in
        // light, and on the dark map it does nothing and the border is what
        // separates it from tiles that sit a hair away in tone.
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
          side: BorderSide(color: palette.border),
        ),
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          // Not disabled while busy — it stays tappable-looking and simply
          // ignores a second tap, because a control that greys out for the
          // second a GPS fix takes reads as broken.
          onTap: onTap,
          child: SizedBox(
            width: 48,
            height: 48,
            child: Center(
              child: busy
                  ? SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: palette.primary,
                      ),
                    )
                  : Icon(Icons.my_location, color: palette.ink, size: 21),
            ),
          ),
        ),
      ),
    );
  }
}

/// Stands in for the map when the Google Maps JS SDK isn't on the page (web
/// only) — almost always a missing or rejected `MAP_SDK_API` dart-define.
class _MapUnavailable extends StatelessWidget {
  const _MapUnavailable();

  @override
  Widget build(BuildContext context) {
    return ColoredBox(
      color: Theme.of(context).colorScheme.surfaceContainerHighest,
      child: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                Icons.map_outlined,
                size: 32,
                color: Theme.of(context).colorScheme.outline,
              ),
              const SizedBox(height: 12),
              Text(
                'Map unavailable',
                style: Theme.of(context).textTheme.titleSmall,
              ),
              const SizedBox(height: 4),
              Text(
                'The Google Maps SDK did not load. Run with '
                '--dart-define=MAP_SDK_API=<key>; see the browser console for '
                'details.',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.outline,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
