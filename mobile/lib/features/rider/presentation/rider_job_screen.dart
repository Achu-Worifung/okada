import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:image_picker/image_picker.dart';

import '../../../core/location/location_service.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_map.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../../calls/presentation/masked_call.dart';
import 'navigation_controller.dart';
import 'rider_controller.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/error_snack.dart';

/// The rider's active job: map + the single next action that advances the
/// lifecycle (confirm pickup → start delivery → complete). Each heartbeat from
/// [RiderController] streams the rider's position to the sender's tracking map.
class RiderJobScreen extends ConsumerStatefulWidget {
  const RiderJobScreen({super.key, required this.delivery});

  final Delivery delivery;

  @override
  ConsumerState<RiderJobScreen> createState() => _RiderJobScreenState();
}

class _RiderJobScreenState extends ConsumerState<RiderJobScreen> {
  late Delivery _delivery = widget.delivery;
  bool _busy = false;
  final _picker = ImagePicker();

  /// How close the rider has to be to a drop-off before it can be completed.
  /// Generous enough to absorb ordinary urban GPS drift.
  static const _arrivalRadiusMeters = 120.0;

  /// Where the rider is navigating right now — the target the live route (and
  /// any wrong-turn reroute) aims at. Delegates to [_destination] so navigation
  /// always tracks the leg the map is drawing: on a multi-drop trip that's the
  /// current waypoint, not the final drop. Null once there's nothing to reach.
  NavTarget? get _navTarget => switch (_delivery.status) {
        DeliveryStatus.accepted ||
        DeliveryStatus.pickedUp ||
        DeliveryStatus.inTransit =>
          (lat: _destination.latitude, lng: _destination.longitude),
        _ => null,
      };

  /// Where the rider was when the current leg began — the origin of the drawn
  /// route. Re-captured each time a leg ends so the next one starts from where
  /// the rider actually is, and held fixed within a leg so the road route isn't
  /// re-fetched (and the camera re-framed) on every position update.
  LatLng? _legOrigin;

  /// The rider's latest position, used to decide whether they have arrived.
  /// Falls back to this local poll when the presence heartbeat isn't running
  /// (e.g. the job was resumed after a cold restart, with the rider offline).
  LatLng? _polledHere;
  Timer? _poll;

  /// Leg one: the rider still has to reach the pickup. Once the package is on
  /// board every remaining leg runs to a drop.
  bool get _headingToPickup => _delivery.status == DeliveryStatus.accepted;

  /// Identifies the leg being ridden, so finishing one re-anchors the route.
  String get _legKey =>
      _headingToPickup ? 'pickup' : (_currentStop?.id ?? 'final');

  @override
  void initState() {
    super.initState();
    _captureLegOrigin();
    _poll = Timer.periodic(const Duration(seconds: 5), (_) => _pollPosition());
    _pollPosition();
  }

  @override
  void dispose() {
    _poll?.cancel();
    super.dispose();
  }

  Future<void> _pollPosition() async {
    // The presence heartbeat already reads GPS while the rider is online; only
    // spend a fix of our own when it isn't feeding us one.
    if (ref.read(riderControllerProvider).location != null) return;
    final here = await ref.read(locationServiceProvider).currentLocation();
    if (here != null && mounted) setState(() => _polledHere = here);
  }

  LatLng? get _here =>
      ref.read(riderControllerProvider).location ?? _polledHere;

  Future<void> _captureLegOrigin() async {
    // Drop the old origin straight away — the previous leg's line is no longer
    // the route being ridden.
    if (_legOrigin != null) setState(() => _legOrigin = null);
    final here = (await ref.read(locationServiceProvider).currentLocation()) ??
        ref.read(riderControllerProvider).location;
    // Null (location off/denied) leaves the leg without a drawn origin; build
    // falls back to the recorded pickup for drop legs.
    if (here != null && mounted) setState(() => _legOrigin = here);
  }

  /// Applies a lifecycle update, re-anchoring the route whenever it moved the
  /// rider onto a new leg (pickup confirmed, or a waypoint delivered).
  void _applyUpdate(Delivery updated) {
    final previousLeg = _legKey;
    setState(() => _delivery = updated);
    if (_legKey != previousLeg) _captureLegOrigin();
  }

  /// The next waypoint still to deliver, once the rider is out for delivery.
  /// Null when there are none left (or the rider isn't in transit yet) — then
  /// the active leg is the final drop.
  DeliveryStop? get _currentStop {
    if (_delivery.status != DeliveryStatus.inTransit) return null;
    for (final stop in _delivery.stops) {
      if (!stop.isDelivered) return stop;
    }
    return null;
  }

  // The active leg's target — a waypoint while any remain, else the final drop.
  String get _targetName => _currentStop?.recipientName ?? _delivery.recipientName;
  String get _targetPhone => _currentStop?.recipientPhone ?? _delivery.recipientPhone;
  bool get _targetProofUploaded =>
      _currentStop?.proofUploaded ?? _delivery.proofUploaded;

  /// Where the active leg ends: the pickup before the package is collected,
  /// then the current waypoint while any remain, else the final drop.
  LatLng get _destination {
    if (_headingToPickup) {
      return LatLng(_delivery.pickupLat, _delivery.pickupLng);
    }
    final stop = _currentStop;
    return LatLng(
      stop?.dropoffLat ?? _delivery.dropoffLat,
      stop?.dropoffLng ?? _delivery.dropoffLng,
    );
  }

  double? _metersTo(LatLng? here) =>
      here == null ? null : LocationService.metersBetween(here, _destination);

  /// Whether the rider has reached the active leg's destination. Without a fix
  /// we can't tell, so we don't hold them up.
  bool _arrived(LatLng? here) {
    final meters = _metersTo(here);
    return meters == null || meters <= _arrivalRadiusMeters;
  }

  /// Out for delivery but not yet at the drop — nothing completes until the
  /// rider is actually there, so the action is withheld.
  bool _awaitingArrival(LatLng? here) =>
      _delivery.status == DeliveryStatus.inTransit && !_arrived(here);

  /// A photo-verified leg needs its proof photo before it can be completed —
  /// the action becomes "Add proof photo" until one exists.
  bool get _needsProofFirst =>
      _delivery.status == DeliveryStatus.inTransit &&
      _delivery.verificationMethod == DeliveryVerification.photo &&
      !_targetProofUploaded;

  String get _actionLabel {
    if (_needsProofFirst) return 'Add proof photo';
    return switch (_delivery.status) {
      DeliveryStatus.accepted => 'Confirm pickup',
      DeliveryStatus.pickedUp => 'Start delivery',
      DeliveryStatus.inTransit =>
        _currentStop != null ? 'Complete stop' : 'Complete delivery',
      _ => 'Done',
    };
  }

  ({String title, String subtitle}) get _copy {
    final stop = _currentStop;
    if (_delivery.status == DeliveryStatus.inTransit && stop != null) {
      final total = _delivery.stops.length + 1; // waypoints + final drop
      return (
        title: 'Stop ${stop.sequence + 1} of $total',
        subtitle: 'To ${stop.recipientName} · ${stop.dropoffAddress}',
      );
    }
    return switch (_delivery.status) {
      DeliveryStatus.accepted => (
          title: 'Head to pickup',
          subtitle: _delivery.pickupAddress,
        ),
      DeliveryStatus.pickedUp => (
          title: 'Deliver the package',
          subtitle: _delivery.dropoffAddress,
        ),
      DeliveryStatus.inTransit => (
          title: _delivery.isMultiDrop ? 'Final drop' : 'On the way',
          subtitle: 'To ${_delivery.recipientName}',
        ),
      _ => (title: 'Delivered', subtitle: 'Nice work — job complete.'),
    };
  }

  /// The single tap handler for the primary button. Routes to proof capture,
  /// waypoint completion, or the plain lifecycle advance as appropriate.
  Future<void> _onPrimary() async {
    if (_busy) return;
    if (_awaitingArrival(_here)) return;
    if (_needsProofFirst) return _captureProof();
    final stop = _currentStop;
    if (stop != null) return _completeStop(stop);
    return _advance();
  }

  Future<void> _advance() async {
    final next = switch (_delivery.status) {
      DeliveryStatus.accepted => DeliveryStatus.pickedUp,
      DeliveryStatus.pickedUp => DeliveryStatus.inTransit,
      DeliveryStatus.inTransit => DeliveryStatus.delivered,
      _ => null,
    };
    if (next == null) return;

    // Completing an OTP delivery: collect the final recipient's code first.
    String? code;
    if (next == DeliveryStatus.delivered &&
        _delivery.verificationMethod == DeliveryVerification.otp) {
      code = await _promptForCode(_delivery.recipientName);
      if (code == null) return; // cancelled
    }

    setState(() => _busy = true);
    try {
      final updated =
          await ref.read(riderApiProvider).advance(_delivery.id, next, code: code);
      if (mounted) _applyUpdate(updated);
    } catch (error) {
      _showError(error);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _completeStop(DeliveryStop stop) async {
    String? code;
    if (_delivery.verificationMethod == DeliveryVerification.otp) {
      code = await _promptForCode(stop.recipientName);
      if (code == null) return;
    }
    setState(() => _busy = true);
    try {
      final updated = await ref
          .read(riderApiProvider)
          .completeStop(_delivery.id, stop.id, code: code);
      if (mounted) _applyUpdate(updated);
    } catch (error) {
      _showError(error);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<String?> _promptForCode(String recipientName) {
    final controller = TextEditingController();
    return showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: context.soma.surface,
        title: Text('Delivery code', style: context.text.h3),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Ask $recipientName for the 4-digit code we texted them.',
              style: context.text.caption,
            ),
            const SizedBox(height: 14),
            TextField(
              controller: controller,
              autofocus: true,
              keyboardType: TextInputType.number,
              maxLength: 4,
              style: context.text.h3,
              textAlign: TextAlign.center,
              decoration: const InputDecoration(
                counterText: '',
                hintText: '••••',
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: Text('Cancel',
                style: context.text.labelBold.copyWith(color: context.soma.textSecondary)),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, controller.text.trim()),
            child: Text('Confirm',
                style: context.text.labelBold.copyWith(color: context.soma.primary)),
          ),
        ],
      ),
    );
  }

  Future<void> _captureProof() async {
    final stop = _currentStop;
    XFile? shot;
    try {
      shot = await _picker.pickImage(source: ImageSource.camera, imageQuality: 80);
    } catch (_) {
      shot = null;
    }
    // Fall back to the gallery if the camera is unavailable (e.g. emulator).
    shot ??= await _picker.pickImage(source: ImageSource.gallery, imageQuality: 80);
    if (shot == null) return;

    setState(() => _busy = true);
    try {
      final bytes = await shot.readAsBytes();
      final api = ref.read(riderApiProvider);
      final updated = stop != null
          ? await api.uploadStopProof(_delivery.id, stop.id,
              bytes: bytes, filename: shot.name)
          : await api.uploadProof(_delivery.id, bytes: bytes, filename: shot.name);
      if (mounted) _applyUpdate(updated);
    } catch (error) {
      _showError(error);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _showError(Object error) {
    if (mounted) {
      showErrorSnack(context, error);
    }
  }

  @override
  Widget build(BuildContext context) {
    final delivered = _delivery.status == DeliveryStatus.delivered;
    final copy = _copy;
    final pickupPoint = LatLng(_delivery.pickupLat, _delivery.pickupLng);
    // Route the leg the rider is actually riding, drawn from where they were
    // when it began — so confirming pickup starts a fresh line from the rider
    // to the drop, rather than leaving the run-to-pickup line on screen. Falls
    // back to the recorded pickup if we never got a fix for this leg.
    final headingToPickup = _headingToPickup;
    final destination = _destination;
    final origin = _legOrigin ?? (headingToPickup ? null : pickupPoint);

    // Watched (not read) so each position update re-evaluates arrival.
    final here =
        ref.watch(riderControllerProvider.select((s) => s.location)) ??
            _polledHere;
    final awaitingArrival = _awaitingArrival(here);

    // Live navigation to the active target. It streams the rider's GPS and, on
    // a wrong turn, recomputes the route from where they now are — surfaced here
    // as a fresh polyline plus a nudge so the rider knows the line changed.
    final target = _navTarget;
    NavRoute? nav;
    if (target != null) {
      ref.listen(navigationProvider(target), (prev, next) {
        final was = prev?.maybeWhen(data: (v) => v.reroutes, orElse: () => 0) ?? 0;
        final now = next.maybeWhen(data: (v) => v.reroutes, orElse: () => 0);
        if (now > was && mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Wrong turn — route recalculated.')),
          );
        }
      });
      nav = ref
          .watch(navigationProvider(target))
          .maybeWhen(data: (v) => v, orElse: () => null);
    }

    return Scaffold(
      body: Stack(
        children: [
          Positioned.fill(
            child: SomaMap(
              pickup: origin,
              dropoff: destination,
              center: destination,
              // On the way to the pickup the rider is the origin (blue dot), and
              // the pickup itself takes the green pin it has everywhere else.
              showOriginMarker: !headingToPickup,
              destinationMark: headingToPickup
                  ? SomaMapMark.origin
                  : SomaMapMark.destination,
              // Live navigation overrides the pickup→dropoff line with the
              // route recomputed from where the rider actually is. Their own
              // position is already the map's blue dot (myLocationEnabled), so
              // riderLocation — the *assigned* rider marker the sender's
              // tracking map draws — is deliberately not set here.
              route: nav?.polyline,
            ),
          ),
          Align(
            alignment: Alignment.bottomCenter,
            child: Container(
              width: double.infinity,
              decoration: BoxDecoration(
                color: context.soma.surface,
                borderRadius: BorderRadius.vertical(top: Radius.circular(26)),
              ),
              child: SafeArea(
                top: false,
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(22, 16, 22, 18),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Container(
                            width: 46,
                            height: 46,
                            decoration: BoxDecoration(
                              color: delivered
                                  ? context.soma.primary
                                  : context.soma.primaryTint,
                              borderRadius: BorderRadius.circular(13),
                            ),
                            child: Icon(
                              delivered ? Icons.check_rounded : Icons.two_wheeler,
                              color: delivered
                                  ? context.soma.onPrimary
                                  : context.soma.primary,
                            ),
                          ),
                          const SizedBox(width: 14),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(copy.title, style: context.text.h3),
                                const SizedBox(height: 2),
                                Text(
                                  copy.subtitle,
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: context.text.caption,
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 16),
                      _JobFacts(
                        recipientName: _targetName,
                        recipientPhone: _targetPhone,
                        earning: _delivery.fare.totalFare,
                        deliveryId: _delivery.id,
                        stopId: _currentStop?.id,
                      ),
                      // What the rider needs at the drop is only useful once
                      // they're there; until then the distance is the news.
                      if (!awaitingArrival &&
                          _delivery.verificationMethod != DeliveryVerification.none &&
                          _delivery.status == DeliveryStatus.inTransit) ...[
                        const SizedBox(height: 12),
                        _VerificationHint(
                          method: _delivery.verificationMethod,
                          proofUploaded: _targetProofUploaded,
                        ),
                      ],
                      const SizedBox(height: 16),
                      if (delivered)
                        PrimaryButton(
                          label: 'Finish',
                          onPressed: () => context.go('/rider'),
                        )
                      else if (awaitingArrival)
                        // The completing action doesn't exist yet — the rider
                        // still has ground to cover.
                        _ArrivalPending(
                          meters: _metersTo(here)!,
                          target: _targetName,
                        )
                      else
                        PrimaryButton(
                          label: _actionLabel,
                          busy: _busy,
                          onPressed: _onPrimary,
                        ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _JobFacts extends StatelessWidget {
  const _JobFacts({
    required this.recipientName,
    required this.recipientPhone,
    required this.earning,
    required this.deliveryId,
    this.stopId,
  });

  final String recipientName;
  final String recipientPhone;
  final double earning;

  /// The delivery being worked, and (for a multi-drop delivery) which drop's
  /// recipient the contact button reaches. Both feed the masked-call flow.
  final String deliveryId;
  final String? stopId;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Column(
        children: [
          Row(
            children: [
              Icon(Icons.person_outline, size: 18, color: context.soma.textSecondary),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  recipientName,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.label,
                ),
              ),
              Text(
                // Cash was retired — every booking is prepaid via Paystack.
                'Paid',
                style: context.text.small,
              ),
              const SizedBox(width: 12),
              // Masked calling: reach the recipient or the sender without ever
              // seeing (or dialing) their real number. Available for the whole
              // active job, not just at the drop.
              ContactButton(
                deliveryId: deliveryId,
                semanticLabel: 'Contact recipient or sender',
                targets: [
                  if (recipientPhone.isNotEmpty)
                    ContactTarget(
                      label: recipientName,
                      target: 'recipient',
                      subtitle: 'Recipient',
                      stopId: stopId,
                    ),
                  const ContactTarget(
                    label: 'Sender',
                    target: 'sender',
                    subtitle: 'Who booked this delivery',
                  ),
                ],
              ),
            ],
          ),
          Divider(height: 20, color: context.soma.border),
          Row(
            children: [
              Text('You earn', style: context.text.label),
              const Spacer(),
              Text(money(earning), style: context.text.titleM),
            ],
          ),
        ],
      ),
    );
  }
}

/// Stands in for the primary button while the rider is still riding to the
/// drop, so completing a delivery is never a thing you can do from across town.
/// Counts down the remaining distance as the position updates.
class _ArrivalPending extends StatelessWidget {
  const _ArrivalPending({required this.meters, required this.target});

  final double meters;
  final String target;

  String get _distance => meters >= 1000
      ? '${(meters / 1000).toStringAsFixed(1)} km'
      : '${meters.round()} m';

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 56,
      padding: const EdgeInsets.symmetric(horizontal: 18),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
        border: Border.all(color: context.soma.border),
      ),
      child: Row(
        children: [
          Icon(Icons.navigation_outlined,
              size: 20, color: context.soma.textSecondary),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              '$_distance to $target',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: context.text.label,
            ),
          ),
          Text('Keep riding', style: context.text.small),
        ],
      ),
    );
  }
}

/// Tells the rider what this delivery needs to be completed (OTP code / photo).
class _VerificationHint extends StatelessWidget {
  const _VerificationHint({required this.method, required this.proofUploaded});

  final DeliveryVerification method;
  final bool proofUploaded;

  @override
  Widget build(BuildContext context) {
    final (icon, text, done) = switch (method) {
      DeliveryVerification.otp => (
          Icons.pin_outlined,
          'Ask the recipient for the code we texted them to complete.',
          false,
        ),
      DeliveryVerification.photo => proofUploaded
          ? (Icons.check_circle, 'Proof photo added.', true)
          : (Icons.photo_camera_outlined, 'Take a proof photo at drop-off.', false),
      DeliveryVerification.none => (Icons.info_outline, '', false),
    };
    final color = done ? context.soma.primary : context.soma.textSecondary;
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: done ? context.soma.primaryTint : context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Row(
        children: [
          Icon(icon, size: 18, color: color),
          const SizedBox(width: 10),
          Expanded(child: Text(text, style: context.text.caption)),
        ],
      ),
    );
  }
}
