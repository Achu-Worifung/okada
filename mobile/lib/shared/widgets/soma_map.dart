import 'dart:math';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../core/location/maps_loader.dart';
import '../../core/providers/providers.dart';
import '../../features/booking/presentation/booking_controller.dart';
import '../../core/theme/palette.dart';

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
    this.interactive = true,
    this.showOriginMarker = true,
    this.destinationHue = BitmapDescriptor.hueRed,
  });

  /// Accra — default center before any point is chosen or a location is read.
  static const accra = LatLng(5.6037, -0.1870);

  final LatLng? pickup;
  final LatLng? dropoff;
  final LatLng? center;

  /// Whether to pin the origin ([pickup]). False on the rider's leg to the
  /// pickup, where the origin is the rider themselves — already the blue dot.
  final bool showOriginMarker;

  /// Hue of the destination ([dropoff]) pin. Red for a drop-off; the rider's
  /// leg to the pickup overrides it to green so the pickup keeps the same
  /// colour it has everywhere else.
  final double destinationHue;

  /// An explicit route polyline to draw instead of the pickup→dropoff line the
  /// map fetches itself. Live navigation supplies this: it's the road route from
  /// the rider's *current* position to their target, recomputed on a wrong turn,
  /// so the drawn line follows the recalculated path rather than the original
  /// pickup→dropoff route. Null falls back to the internally fetched route.
  final List<LatLng>? route;

  /// Ambient online riders to scatter on the map, keyed by a stable id so each
  /// marker glides to its next position instead of jumping. Empty hides them.
  final Map<String, LatLng> nearbyRiders;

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

  /// Brand-coloured okada dot, rendered once; null until it's ready.
  BitmapDescriptor? _riderIcon;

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

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // The rider marker is painted once into a bitmap rather than read per
    // frame, so it has to be repainted when the scheme changes. This can't live
    // in initState: reading an inherited widget there is illegal, and until the
    // palette moved into the theme this call did exactly that.
    final palette = context.soma;
    if (palette != _iconPalette) {
      _iconPalette = palette;
      _buildRiderIcon();
    }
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

  Future<void> _buildRiderIcon() async {
    const size = 40.0;
    final recorder = ui.PictureRecorder();
    final canvas = Canvas(recorder);
    const center = Offset(size / 2, size / 2);
    canvas.drawCircle(
      center.translate(0, 1),
      13,
      Paint()..color = Colors.black.withValues(alpha: 0.18),
    );
    canvas.drawCircle(center, 13, Paint()..color = Colors.white);
    canvas.drawCircle(center, 10, Paint()..color = context.soma.primary);
    final image = await recorder
        .endRecording()
        .toImage(size.toInt(), size.toInt());
    final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
    if (bytes != null && mounted) {
      setState(
        () => _riderIcon = BitmapDescriptor.bytes(bytes.buffer.asUint8List()),
      );
    }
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

    // The map itself is only rebuilt while a marker is in motion; in steady
    // state the AnimatedBuilder sits idle and no marker churn occurs.
    return AnimatedBuilder(
      animation: Listenable.merge([_riderCtrl, _nearbyCtrl, _riderLocCtrl]),
      builder: (context, _) => GoogleMap(
        initialCameraPosition: CameraPosition(
          target: _initialTarget,
          zoom: 14.5,
        ),
        onMapCreated: _onMapCreated,
        myLocationEnabled: true,
        myLocationButtonEnabled: widget.interactive,
        zoomControlsEnabled: false,
        compassEnabled: false,
        mapToolbarEnabled: false,
        tiltGesturesEnabled: false,
        rotateGesturesEnabled: false,
        zoomGesturesEnabled: widget.interactive,
        scrollGesturesEnabled: widget.interactive,
        markers: _markers,
        polylines: _polylinesFor(routePoints),
      ),
    );
  }

  Set<Marker> get _markers {
    final points = _points;
    final nearbyIcon =
        _riderIcon ?? BitmapDescriptor.defaultMarkerWithHue(BitmapDescriptor.hueOrange);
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
          icon: nearbyIcon,
        ),
      if (widget.pickup != null && widget.showOriginMarker)
        Marker(
          markerId: const MarkerId('pickup'),
          position: widget.pickup!,
          icon: BitmapDescriptor.defaultMarkerWithHue(
            BitmapDescriptor.hueGreen,
          ),
        ),
      if (widget.dropoff != null)
        Marker(
          markerId: const MarkerId('dropoff'),
          position: widget.dropoff!,
          icon: BitmapDescriptor.defaultMarkerWithHue(widget.destinationHue),
        ),
      // Prefer the rider's real GPS position; fall back to the status-derived
      // point along the route until the first location frame arrives.
      if (_toRiderLoc != null)
        Marker(
          markerId: const MarkerId('rider'),
          position: _currentRiderLoc()!,
          anchor: const Offset(0.5, 0.5),
          flat: true,
          icon: BitmapDescriptor.defaultMarkerWithHue(
            BitmapDescriptor.hueAzure,
          ),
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
          icon: BitmapDescriptor.defaultMarkerWithHue(
            BitmapDescriptor.hueAzure,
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
