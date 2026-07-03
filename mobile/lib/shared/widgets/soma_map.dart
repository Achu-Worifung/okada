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
    this.interactive = true,
  });

  /// Accra — default center before any point is chosen or a location is read.
  static const accra = LatLng(5.6037, -0.1870);

  final LatLng? pickup;
  final LatLng? dropoff;
  final LatLng? center;
  final bool interactive;

  @override
  ConsumerState<SomaMap> createState() => _SomaMapState();
}

class _SomaMapState extends ConsumerState<SomaMap> {
  GoogleMapController? _controller;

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
  }

  @override
  Widget build(BuildContext context) {
    final points = _points;

    return GoogleMap(
      initialCameraPosition: CameraPosition(target: _initialTarget, zoom: 14.5),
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
      markers: {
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
      },
      polylines: {
        if (points.length >= 2)
          Polyline(
            polylineId: const PolylineId('route'),
            points: points,
            width: 4,
            color: SomaColors.primary,
          ),
      },
    );
  }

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
