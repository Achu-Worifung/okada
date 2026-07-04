import 'dart:math';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../core/providers/providers.dart';
import '../../core/theme/colors.dart';

/// Real map rendered with the Google Maps SDK (key supplied via `MAP_SDK_API`).
/// Shows the user's live location (blue dot) and optional pickup/dropoff pins,
/// fitting the camera to the route when both are set.
class SomaMap extends ConsumerStatefulWidget {
  const SomaMap({
    super.key,
    this.pickup,
    this.dropoff,
    this.center,
    this.riderProgress,
    this.interactive = true,
  });

  /// Accra — default center before any point is chosen or a location is read.
  static const accra = LatLng(5.6037, -0.1870);

  final LatLng? pickup;
  final LatLng? dropoff;
  final LatLng? center;

  /// Rider position along the pickup→dropoff line as a fraction (0 = at pickup,
  /// 1 = at dropoff). Status-derived (the tracking channel carries lifecycle,
  /// not GPS), so it advances only when the real delivery status advances. Null
  /// hides the rider marker. Requires both [pickup] and [dropoff].
  final double? riderProgress;
  final bool interactive;

  @override
  ConsumerState<SomaMap> createState() => _SomaMapState();
}

class _SomaMapState extends ConsumerState<SomaMap>
    with SingleTickerProviderStateMixin {
  GoogleMapController? _controller;

  /// Drives the rider marker smoothly between two status-derived positions when
  /// the delivery advances. One-shot per transition; idle in steady state.
  late final AnimationController _riderCtrl;

  @override
  void initState() {
    super.initState();
    _riderCtrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1200),
      value: widget.riderProgress ?? 0,
    );
  }

  @override
  void dispose() {
    _riderCtrl.dispose();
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
  }

  @override
  Widget build(BuildContext context) {
    // The map itself is only rebuilt while the rider is in motion; in steady
    // state the AnimatedBuilder sits idle and no marker churn occurs.
    return AnimatedBuilder(
      animation: _riderCtrl,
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
        polylines: _polylines,
      ),
    );
  }

  Set<Marker> get _markers {
    final points = _points;
    return {
      if (widget.pickup != null)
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
        ),
      if (widget.riderProgress != null && points.length >= 2)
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

  Set<Polyline> get _polylines {
    final points = _points;
    return {
      if (points.length >= 2)
        Polyline(
          polylineId: const PolylineId('route'),
          points: points,
          width: 4,
          color: SomaColors.primary,
        ),
    };
  }

  static LatLng _lerpLatLng(LatLng a, LatLng b, double t) => LatLng(
    a.latitude + (b.latitude - a.latitude) * t,
    a.longitude + (b.longitude - a.longitude) * t,
  );

  Future<void> _onMapCreated(GoogleMapController controller) async {
    _controller = controller;
    final points = _points;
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
