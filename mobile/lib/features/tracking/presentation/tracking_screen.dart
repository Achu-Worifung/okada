import 'dart:typed_data';

import 'package:flutter/foundation.dart' show kReleaseMode;
import 'package:intl/intl.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../shared/widgets/soma_map.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/booking_controller.dart';
import '../../../shared/utils/money.dart';
import '../../calls/presentation/masked_call.dart';
import '../../disputes/presentation/disputes_providers.dart';
import 'tracking_controller.dart';
import 'widgets/connection_pill.dart';
import 'widgets/pulse_rings.dart';
import 'widgets/push_nudge.dart';
import '../../../shared/widgets/status_timeline.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/error_snack.dart';

/// A scheduled dispatch time as "Today/Tomorrow/date, h:mm a".
String _formatScheduleTime(DateTime? dt) {
  if (dt == null) return 'the scheduled time';
  final local = dt.toLocal();
  final now = DateTime.now();
  final startOfToday = DateTime(now.year, now.month, now.day);
  final startOfThat = DateTime(local.year, local.month, local.day);
  final days = startOfThat.difference(startOfToday).inDays;
  final time = DateFormat('h:mm a').format(local);
  if (days == 0) return 'today, $time';
  if (days == 1) return 'tomorrow, $time';
  if (days > 1 && days < 7) return '${DateFormat('EEE').format(local)}, $time';
  return DateFormat('d MMM, h:mm a').format(local);
}

/// Screens 09–12 — one screen that re-renders as the live status advances:
/// Finding a rider → On the way → In transit → Delivered.
class TrackingScreen extends ConsumerWidget {
  const TrackingScreen({super.key, required this.deliveryId});

  final String deliveryId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final detail = ref.watch(deliveryDetailProvider(deliveryId));
    final liveStatus = ref.watch(trackingStatusProvider(deliveryId));

    return detail.when(
      loading: () => const _Loading(),
      error: (e, _) => _ErrorView(
        message: asApiException(e).message,
        onRetry: () => ref.invalidate(deliveryDetailProvider(deliveryId)),
        onClose: () => _exit(context),
      ),
      data: (delivery) {
        // Fall back to the fetched status until the first live message lands.
        final live = liveStatus.maybeWhen(
          data: (s) => s,
          orElse: () => null,
        );
        final status = live?.status ?? delivery.status;
        final connection = live?.connection ?? TrackingConnection.connecting;
        final deliveredStopIds = live?.deliveredStopIds ?? const <String>{};
        final delivered = status == DeliveryStatus.delivered;

        return Scaffold(
          body: Stack(
            children: [
              Positioned.fill(
                child: delivered
                    ? ColoredBox(color: context.soma.primaryTint)
                    : SomaMap(
                        pickup: LatLng(
                          delivery.pickupLat,
                          delivery.pickupLng,
                        ),
                        dropoff: LatLng(
                          delivery.dropoffLat,
                          delivery.dropoffLng,
                        ),
                        riderProgress: _riderProgress(status),
                        riderLocation: live?.riderPosition,
                      ),
              ),
              Align(
                alignment: Alignment.bottomCenter,
                child: _StatusSheet(
                  delivery: delivery,
                  status: status,
                  connection: connection,
                  deliveredStopIds: deliveredStopIds,
                  activeStopId: live?.activeStopId,
                  onAdvance: () => _advance(ref, status),
                  onDone: () => context.go('/home'),
                ),
              ),
              // The delivery carries on without the sender watching — they can
              // leave any time and return from Activity.
              _CloseOverlay(onTap: () => _exit(context)),
            ],
          ),
        );
      },
    );
  }

  /// Leave tracking. Pops back to wherever the screen was opened from
  /// (Activity, a push-notification tap); with nothing to pop, lands on the
  /// Activity list where this order can be reopened.
  static void _exit(BuildContext context) {
    if (context.canPop()) {
      context.pop();
    } else {
      context.go('/activity');
    }
  }

  /// Rider position along the route as a fraction, derived from lifecycle status
  /// (the channel carries status, not GPS). Null before a rider exists.
  double? _riderProgress(DeliveryStatus status) => switch (status) {
        DeliveryStatus.accepted => 0.0,
        DeliveryStatus.pickedUp => 0.12,
        DeliveryStatus.inTransit => 0.66,
        DeliveryStatus.delivered => 1.0,
        _ => null,
      };

  Future<void> _advance(WidgetRef ref, DeliveryStatus current) async {
    final next = nextStatus(current);
    if (next == null) return;
    await ref.read(deliveryRepositoryProvider).advanceStatus(deliveryId, next);
    // The WS pushes the new status, which re-renders the screen.
  }
}

/// A floating close button pinned to the top-left of the screen — the way out
/// of tracking while the delivery is still in flight (before "Done" exists).
/// Solid surface + shadow so it stays legible over the map.
class _CloseOverlay extends StatelessWidget {
  const _CloseOverlay({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Positioned(
      top: 0,
      left: 0,
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 10, 0, 0),
          child: Semantics(
            button: true,
            label: 'Close tracking',
            child: Material(
              color: context.soma.surface,
              elevation: 2,
              shadowColor: Colors.black26,
              // The shadow is what lifts this off the map in light. On the dark
              // map a black shadow does nothing and surface sits within a
              // hair of mapBase, so the button would vanish — the hairline is
              // what separates it there.
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(12),
                side: BorderSide(color: context.soma.border),
              ),
              child: InkWell(
                borderRadius: BorderRadius.circular(12),
                onTap: onTap,
                child: SizedBox(
                  width: 44,
                  height: 44,
                  child: Icon(Icons.arrow_back, color: context.soma.ink, size: 22),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _StatusSheet extends StatelessWidget {
  const _StatusSheet({
    required this.delivery,
    required this.status,
    required this.connection,
    required this.deliveredStopIds,
    required this.onAdvance,
    required this.onDone,
    this.activeStopId,
  });

  final Delivery delivery;
  final DeliveryStatus status;
  final TrackingConnection connection;
  final Set<String> deliveredStopIds;
  final String? activeStopId;
  final VoidCallback onAdvance;
  final VoidCallback onDone;

  ({String title, String subtitle, IconData icon}) get _copy {
    // A booked-ahead delivery hasn't started searching yet — say so, rather
    // than the live "finding a rider" that applies once dispatch kicks off.
    if (status == DeliveryStatus.pending && delivery.isUpcoming) {
      return (
        title: 'Scheduled',
        subtitle:
            "We'll find a rider at ${_formatScheduleTime(delivery.scheduledAt)}.",
        icon: Icons.schedule,
      );
    }
    return switch (status) {
        DeliveryStatus.pending => (
          title: 'Finding a rider…',
          subtitle: 'Matching you with a nearby okada rider.',
          icon: Icons.radar,
        ),
        DeliveryStatus.accepted => (
          title: 'Rider on the way',
          subtitle: 'Your rider is heading to the pickup point.',
          icon: Icons.two_wheeler,
        ),
        DeliveryStatus.pickedUp => (
          title: 'Package picked up',
          subtitle: 'Your package is now with the rider.',
          icon: Icons.inventory_2_outlined,
        ),
        DeliveryStatus.inTransit => (
          title: 'In transit',
          subtitle: 'On the way to ${delivery.recipientName}.',
          icon: Icons.local_shipping_outlined,
        ),
        DeliveryStatus.delivered => (
          title: 'Delivered',
          subtitle: 'Delivered to ${delivery.recipientName}. Thank you!',
          icon: Icons.check_circle,
        ),
        DeliveryStatus.cancelled => (
          title: 'Cancelled',
          subtitle: 'This delivery was cancelled.',
          icon: Icons.cancel_outlined,
        ),
        DeliveryStatus.expired => (
          title: 'No rider found',
          subtitle: "We couldn't find a rider nearby. Please try again.",
          icon: Icons.search_off,
        ),
      };
  }

  @override
  Widget build(BuildContext context) {
    final copy = _copy;
    final delivered = status == DeliveryStatus.delivered;
    final cancelled = status == DeliveryStatus.cancelled;
    final expired = status == DeliveryStatus.expired;
    final terminal = delivered || cancelled || expired;
    final searching = status == DeliveryStatus.pending;
    // Cancellable only before the rider is holding the package.
    final cancellable = status == DeliveryStatus.pending ||
        status == DeliveryStatus.accepted;
    final reduceMotion = MediaQuery.of(context).disableAnimations;

    // Icon chip: green for delivered, red for cancelled, tinted-green in flight.
    final (Color chipBg, Color chipFg) = delivered
        ? (context.soma.primary, context.soma.onPrimary)
        : (cancelled || expired)
            ? (context.soma.dangerTint, context.soma.danger)
            : (context.soma.primaryTint, context.soma.primary);

    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: context.soma.surface,
        borderRadius: BorderRadius.vertical(top: Radius.circular(26)),
      ),
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(22, 14, 22, 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Connection health — only meaningful while a delivery is live.
              if (!terminal)
                Align(
                  alignment: Alignment.centerRight,
                  child: ConnectionPill(connection: connection),
                ),
              if (!terminal) const SizedBox(height: 12),
              // The header crossfades to the next state as the delivery advances,
              // so progress reads as motion rather than an abrupt swap.
              if (delivered)
                _DeliveredHeader(recipientName: delivery.recipientName)
              else
                AnimatedSwitcher(
                duration: Duration(milliseconds: reduceMotion ? 1 : 260),
                switchInCurve: Curves.easeOutCubic,
                switchOutCurve: Curves.easeInCubic,
                transitionBuilder: (child, animation) => FadeTransition(
                  opacity: animation,
                  child: SlideTransition(
                    position: Tween<Offset>(
                      begin: const Offset(0, 0.14),
                      end: Offset.zero,
                    ).animate(animation),
                    child: child,
                  ),
                ),
                child: Row(
                  key: ValueKey(status),
                  children: [
                    PulseRings(
                      active: searching,
                      color: context.soma.primary,
                      size: 52,
                      child: Container(
                        width: 52,
                        height: 52,
                        decoration: BoxDecoration(
                          color: chipBg,
                          borderRadius: BorderRadius.circular(14),
                        ),
                        child: Icon(copy.icon, color: chipFg, size: 26),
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
              ),
              if (!terminal) ...[
                const SizedBox(height: 18),
                StatusTimeline(
                  step: deliveryTimelineSteps.indexOf(status),
                  stepCount: deliveryTimelineSteps.length,
                ),
                // Right under the timeline, because that is the thing the
                // notification would follow you out of the app with. Shows
                // itself only when notifications are off and still askable.
                const PushNudge(),
              ],
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: context.soma.bgSofter,
                  borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        delivery.dropoffAddress,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: context.text.label,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Text(
                      money(delivery.fare.totalFare),
                      style: context.text.titleM,
                    ),
                  ],
                ),
              ),
              // Reach the rider through a masked number, any time they're
              // assigned and the trip is live — not only at pickup/drop-off.
              if (!terminal && !searching && delivery.riderId != null) ...[
                const SizedBox(height: 12),
                _ContactRider(deliveryId: delivery.id),
              ],
              // What happens at the door. The sender picked this several
              // screens back during booking, and the moment it matters is now,
              // while the rider is on the way — not least because they may
              // need to tell the recipient to expect a PIN.
              if (!terminal && delivery.verificationMethod.isRequired) ...[
                const SizedBox(height: 16),
                _HandoverNote(method: delivery.verificationMethod),
              ],
              const SizedBox(height: 16),
              if (delivery.isMultiDrop) ...[
                _StopsProgress(
                  delivery: delivery,
                  finalDelivered: delivered,
                  deliveredStopIds: deliveredStopIds,
                  activeStopId: activeStopId,
                ),
                const SizedBox(height: 16),
              ],
              if (delivered) ...[
                if (delivery.verificationMethod == DeliveryVerification.photo &&
                    delivery.proofUploaded) ...[
                  _ProofPhoto(deliveryId: delivery.id),
                  const SizedBox(height: 16),
                ],
                _RiderRating(deliveryId: delivery.id, initialRating: delivery.rating),
                const SizedBox(height: 12),
                _ReportProblem(
                  deliveryId: delivery.id,
                  disputableUntil: delivery.disputableUntil,
                ),
                const SizedBox(height: 16),
              ],
              if (terminal)
                PrimaryButton(label: 'Done', onPressed: onDone)
              else ...[
                // Dev-only control that drives the lifecycle while the rider app
                // is stubbed; never shipped to real senders.
                if (!kReleaseMode)
                  OutlinedButton(
                    onPressed: onAdvance,
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size.fromHeight(52),
                      side: BorderSide(
                        color: context.soma.border,
                        width: 1.5,
                      ),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(
                          SomaSpacing.radiusButton,
                        ),
                      ),
                    ),
                    child: Text(
                      'Advance status (demo)',
                      style: context.text.label.copyWith(
                        color: context.soma.textSecondary,
                      ),
                    ),
                  ),
                if (cancellable)
                  Center(child: _CancelButton(deliveryId: delivery.id)),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// A tappable "call your rider" row shown while the trip is live. Routes the
/// call through a masked number so the sender never sees the rider's real one.
/// A quiet reminder of the confirmation the sender asked for at booking.
class _HandoverNote extends StatelessWidget {
  const _HandoverNote({required this.method});

  final DeliveryVerification method;

  @override
  Widget build(BuildContext context) {
    final icon = method == DeliveryVerification.otp
        ? Icons.pin_outlined
        : Icons.photo_camera_outlined;
    return Semantics(
      container: true,
      label: '${method.label}. ${method.handoverNote}',
      excludeSemantics: true,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(
          color: context.soma.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, size: 19, color: context.soma.textSecondary),
            const SizedBox(width: 11),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(method.label, style: context.text.labelBold),
                  const SizedBox(height: 2),
                  Text(method.handoverNote, style: context.text.small),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ContactRider extends ConsumerWidget {
  const _ContactRider({required this.deliveryId});

  final String deliveryId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      onTap: () => placeMaskedCall(
        context,
        ref,
        deliveryId: deliveryId,
        target: 'rider',
      ),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: context.soma.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        ),
        child: Row(
          children: [
            CircleAvatar(
              radius: 18,
              backgroundColor: context.soma.primaryTint,
              child: Icon(Icons.call, color: context.soma.primary, size: 18),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Call your rider', style: context.text.label),
                  const SizedBox(height: 2),
                  Text(
                    'Connects through a private number.',
                    style: context.text.caption,
                  ),
                ],
              ),
            ),
            Icon(Icons.chevron_right, color: context.soma.textSecondary),
          ],
        ),
      ),
    );
  }
}

/// The arrival moment. A one-shot check flourish + warm copy so the end of the
/// journey lands as a genuine "it's there" rather than a silent dismissal.
class _DeliveredHeader extends StatefulWidget {
  const _DeliveredHeader({required this.recipientName});

  final String recipientName;

  @override
  State<_DeliveredHeader> createState() => _DeliveredHeaderState();
}

class _DeliveredHeaderState extends State<_DeliveredHeader>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 640),
  )..forward();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.of(context).disableAnimations;
    if (reduceMotion && _c.value != 1) _c.value = 1;
    final pop = CurvedAnimation(parent: _c, curve: Curves.easeOutCubic);

    return SizedBox(
      width: double.infinity,
      child: Column(
        children: [
          SizedBox(
            width: 92,
            height: 92,
            child: AnimatedBuilder(
              animation: pop,
              builder: (context, child) {
                final t = pop.value;
                return Stack(
                  alignment: Alignment.center,
                  children: [
                    // One-shot ring flourish that expands and fades once.
                    Container(
                      width: 60 + 32 * t,
                      height: 60 + 32 * t,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: context.soma.primary.withValues(
                          alpha: (1 - t) * 0.25,
                        ),
                      ),
                    ),
                    Transform.scale(
                      scale: 0.6 + 0.4 * t,
                      child: Opacity(opacity: t.clamp(0, 1), child: child),
                    ),
                  ],
                );
              },
              child: Container(
                width: 60,
                height: 60,
                decoration: BoxDecoration(
                  color: context.soma.primary,
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  Icons.check_rounded,
                  color: context.soma.onPrimary,
                  size: 34,
                ),
              ),
            ),
          ),
          const SizedBox(height: 14),
          Text('Delivered!', style: context.text.h1),
          const SizedBox(height: 4),
          Text(
            'Handed to ${widget.recipientName}. Nice one — thanks for '
            'sending with OkadaDrop.',
            textAlign: TextAlign.center,
            style: context.text.body,
          ),
        ],
      ),
    );
  }
}

/// The rider's proof-of-delivery photo, shown to the sender once delivered.
/// Tapping opens it full-screen. Fails quietly — a missing photo shouldn't
/// clutter the arrival moment.
class _ProofPhoto extends ConsumerWidget {
  const _ProofPhoto({required this.deliveryId});

  final String deliveryId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final proof = ref.watch(deliveryProofProvider(deliveryId));
    return proof.when(
      loading: () => SizedBox(
        height: 64,
        child: Center(
          child: CircularProgressIndicator(color: context.soma.primary),
        ),
      ),
      error: (_, __) => const SizedBox.shrink(),
      data: (bytes) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Proof of delivery', style: context.text.labelBold),
          const SizedBox(height: 8),
          GestureDetector(
            onTap: () => _showProofImage(context, bytes),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
              child: Image.memory(
                bytes,
                width: double.infinity,
                height: 160,
                fit: BoxFit.cover,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Opens an image full-screen with pinch-to-zoom.
void _showProofImage(BuildContext context, Uint8List bytes) {
  showDialog<void>(
    context: context,
    builder: (_) => Dialog(
      backgroundColor: Colors.transparent,
      insetPadding: const EdgeInsets.all(16),
      child: InteractiveViewer(
        child: ClipRRect(
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
          child: Image.memory(bytes),
        ),
      ),
    ),
  );
}

/// Per-drop progress for a multi-drop delivery: every waypoint (in order) plus
/// the final drop, each marked delivered or pending. A waypoint counts as
/// delivered when the live channel says so or its fetched status already does.
/// Delivered photo-verified drops offer a "View photo" link.
class _StopsProgress extends StatelessWidget {
  const _StopsProgress({
    required this.delivery,
    required this.finalDelivered,
    required this.deliveredStopIds,
    this.activeStopId,
  });

  final Delivery delivery;
  final bool finalDelivered;
  final Set<String> deliveredStopIds;
  final String? activeStopId;

  @override
  Widget build(BuildContext context) {
    final photo = delivery.verificationMethod == DeliveryVerification.photo;
    final total = delivery.stops.length + 1;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Drop-offs ($total)', style: context.text.labelBold),
          const SizedBox(height: 10),
          for (final stop in delivery.stops)
            _StopRow(
              index: stop.sequence + 1,
              name: stop.recipientName,
              address: stop.dropoffAddress,
              delivered: stop.isDelivered || deliveredStopIds.contains(stop.id),
              // A live frame outranks the fetched status: the id it names is
              // the leg being ridden as of the last update.
              inTransit: activeStopId == null
                  ? stop.isInTransit
                  : activeStopId == stop.id,
              photoRef: photo ? (delivery.id, stop.id) : null,
            ),
          _StopRow(
            index: total,
            name: delivery.recipientName,
            address: delivery.dropoffAddress,
            delivered: finalDelivered,
            // The final drop has no stop row of its own, so it's the active leg
            // exactly when every waypoint before it is done.
            inTransit: !finalDelivered &&
                delivery.stops.every(
                  (s) => s.isDelivered || deliveredStopIds.contains(s.id),
                ),
            isFinal: true,
          ),
        ],
      ),
    );
  }
}

class _StopRow extends StatelessWidget {
  const _StopRow({
    required this.index,
    required this.name,
    required this.address,
    required this.delivered,
    this.inTransit = false,
    this.photoRef,
    this.isFinal = false,
  });

  final int index;
  final String name;
  final String address;
  final bool delivered;

  /// The drop the rider is riding to right now. Only meaningful while not yet
  /// [delivered]; delivered always wins.
  final bool inTransit;

  /// (deliveryId, stopId) for a waypoint's proof; null for none/OTP or the
  /// final drop (whose proof shows in the big _ProofPhoto below).
  final (String, String)? photoRef;
  final bool isFinal;

  @override
  Widget build(BuildContext context) {
    final active = inTransit && !delivered;
    // Three states, each carrying its own shape as well as its own colour, so
    // the row still reads without colour vision: a tick when done, a moving
    // okada on the leg being ridden, a plain number for the ones still waiting.
    final (Color fill, Color? ring, Widget mark) = switch ((delivered, active)) {
      (true, _) => (
          context.soma.primary,
          null,
          Icon(Icons.check, size: 13, color: context.soma.onPrimary),
        ),
      (_, true) => (
          context.soma.primaryTint,
          context.soma.primary,
          Icon(Icons.two_wheeler, size: 13, color: context.soma.primary),
        ),
      _ => (context.soma.border, null, Text('$index', style: context.text.small)),
    };

    return Semantics(
      container: true,
      label: [
        isFinal ? '$name, final drop' : 'Drop $index, $name',
        address,
        if (delivered) 'delivered' else if (active) 'on the way now' else 'waiting',
      ].join('. '),
      excludeSemantics: true,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Row(
          children: [
            Container(
              width: 22,
              height: 22,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                color: fill,
                shape: BoxShape.circle,
                border: ring == null ? null : Border.all(color: ring, width: 1.5),
              ),
              child: mark,
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    isFinal ? '$name · Final drop' : name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.label,
                  ),
                  Text(
                    address,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.small,
                  ),
                ],
              ),
            ),
            if (delivered && photoRef != null)
              _ViewStopPhotoButton(deliveryId: photoRef!.$1, stopId: photoRef!.$2)
            // The trailing slot is free until a drop is done, so the active leg
            // spells its state out in words rather than relying on the dot.
            else if (active) ...[
              const SizedBox(width: 8),
              Text(
                'On the way',
                style: context.text.small.copyWith(
                  color: context.soma.primary,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// A "View photo" link for a delivered waypoint — fetches the proof lazily on
/// tap and shows it full-screen.
class _ViewStopPhotoButton extends ConsumerWidget {
  const _ViewStopPhotoButton({required this.deliveryId, required this.stopId});

  final String deliveryId;
  final String stopId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return TextButton(
      onPressed: () async {
        try {
          final bytes = await ref.read(
            deliveryStopProofProvider((deliveryId: deliveryId, stopId: stopId))
                .future,
          );
          if (context.mounted) _showProofImage(context, bytes);
        } catch (_) {
          if (context.mounted) {
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text("Couldn't load the photo.")),
            );
          }
        }
      },
      child: Text(
        'Photo',
        style: context.text.small
            .copyWith(color: context.soma.primary, fontWeight: FontWeight.w700),
      ),
    );
  }
}

/// A quick, tactile rider rating for the delivered state. Tapping a star
/// submits immediately (one rating per delivery — the backend rejects a
/// second attempt, so once submitted the stars become read-only).
class _RiderRating extends ConsumerStatefulWidget {
  const _RiderRating({required this.deliveryId, this.initialRating});

  final String deliveryId;
  final int? initialRating;

  @override
  ConsumerState<_RiderRating> createState() => _RiderRatingState();
}

class _RiderRatingState extends ConsumerState<_RiderRating> {
  late int _rating = widget.initialRating ?? 0;
  late bool _submitted = widget.initialRating != null;
  bool _busy = false;

  Future<void> _rate(int stars) async {
    if (_busy || _submitted) return;
    setState(() {
      _rating = stars;
      _busy = true;
    });
    try {
      await ref
          .read(deliveryRepositoryProvider)
          .rateDelivery(widget.deliveryId, stars);
      if (mounted) setState(() => _submitted = true);
    } catch (error) {
      if (mounted) {
        setState(() => _rating = widget.initialRating ?? 0);
        showErrorSnack(context, error);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 16),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Column(
        children: [
          Text(
            _submitted ? 'Thanks — that helps riders.' : 'Rate your rider',
            style: context.text.labelBold,
          ),
          const SizedBox(height: 10),
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              for (var i = 1; i <= 5; i++)
                _Star(
                  filled: i <= _rating,
                  index: i,
                  onTap: () => _rate(i),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

/// A quiet way out when something went wrong with the delivery. Opens the
/// report flow; once a report exists for this delivery it flips to a settled
/// "we're on it" state so the sender can't (and needn't) file twice.
class _ReportProblem extends ConsumerWidget {
  const _ReportProblem({required this.deliveryId, this.disputableUntil});

  final String deliveryId;

  /// When reporting closes. Null means no deadline applies.
  final DateTime? disputableUntil;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final disputes = ref.watch(myDisputesProvider);
    final existing = disputes.maybeWhen(
      data: (list) {
        for (final d in list) {
          if (d.deliveryId == deliveryId) return d;
        }
        return null;
      },
      orElse: () => null,
    );

    if (existing != null) {
      return Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 16),
        decoration: BoxDecoration(
          color: context.soma.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        ),
        child: Row(
          children: [
            Icon(Icons.flag_outlined, size: 19, color: context.soma.textSecondary),
            const SizedBox(width: 11),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Problem reported', style: context.text.labelBold),
                  const SizedBox(height: 2),
                  Text(
                    existing.status.isClosed
                        ? 'Reviewed — ${existing.status.label.toLowerCase()}.'
                        : "Our team is reviewing your report.",
                    style: context.text.small,
                  ),
                ],
              ),
            ),
          ],
        ),
      );
    }

    // Past the deadline the server refuses the report, so don't offer a form
    // the sender would fill in and lose. Point them somewhere that still works
    // instead of leaving a dead control on the screen.
    final deadline = disputableUntil;
    if (deadline != null && DateTime.now().isAfter(deadline)) {
      return Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 16),
        decoration: BoxDecoration(
          color: context.soma.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        ),
        child: Row(
          children: [
            Icon(Icons.flag_outlined, size: 19, color: context.soma.textMuted),
            const SizedBox(width: 11),
            Expanded(
              child: Text(
                'The window for reporting a problem with this delivery has '
                'closed. Contact support if you still need help.',
                style: context.text.small.copyWith(
                  color: context.soma.textSecondary,
                ),
              ),
            ),
          ],
        ),
      );
    }

    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      onTap: () => context.push('/report/$deliveryId'),
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 16),
        decoration: BoxDecoration(
          color: context.soma.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        ),
        child: Row(
          children: [
            Icon(Icons.flag_outlined, size: 19, color: context.soma.textSecondary),
            const SizedBox(width: 11),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Report a problem with this delivery',
                    style: context.text.labelBold,
                  ),
                  if (deadline != null) ...[
                    const SizedBox(height: 2),
                    Text(
                      'Open until ${_deadlineLabel(deadline)}',
                      style: context.text.small.copyWith(
                        color: context.soma.textSecondary,
                      ),
                    ),
                  ],
                ],
              ),
            ),
            Icon(Icons.chevron_right, size: 20, color: context.soma.textMuted),
          ],
        ),
      ),
    );
  }
}

/// The reporting deadline in words a sender can act on. Hours while it's close
/// enough to matter today, a date once it isn't — "until 11 August" is no use
/// when the answer is "you have three hours".
String _deadlineLabel(DateTime deadline) {
  final left = deadline.difference(DateTime.now());
  if (left.inHours < 1) return '${left.inMinutes.clamp(1, 59)} more minutes';
  if (left.inHours < 24) {
    final h = left.inHours;
    return '$h more ${h == 1 ? 'hour' : 'hours'}';
  }
  final d = left.inDays;
  return '$d more ${d == 1 ? 'day' : 'days'}';
}

class _Star extends StatelessWidget {
  const _Star({
    required this.filled,
    required this.index,
    required this.onTap,
  });

  final bool filled;
  final int index;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.of(context).disableAnimations;
    return Semantics(
      button: true,
      label: 'Rate $index of 5',
      child: InkResponse(
        onTap: onTap,
        radius: 24,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
          child: AnimatedScale(
            scale: filled ? 1.0 : 0.9,
            duration: Duration(milliseconds: reduceMotion ? 1 : 160),
            curve: Curves.easeOutCubic,
            child: Icon(
              filled ? Icons.star_rounded : Icons.star_outline_rounded,
              size: 34,
              color: filled ? context.soma.primary : context.soma.border,
            ),
          ),
        ),
      ),
    );
  }
}

/// The sender's emergency exit while a delivery is still early. Confirms first,
/// then cancels; the WS pushes the terminal `cancelled` state on success.
class _CancelButton extends ConsumerStatefulWidget {
  const _CancelButton({required this.deliveryId});

  final String deliveryId;

  @override
  ConsumerState<_CancelButton> createState() => _CancelButtonState();
}

class _CancelButtonState extends ConsumerState<_CancelButton> {
  bool _busy = false;

  Future<void> _cancel() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: context.soma.surface,
        title: Text('Cancel this delivery?', style: context.text.h3),
        content: Text(
          "Your rider will be released and the pickup called off. You won't "
          'be charged for a cancelled delivery.',
          style: context.text.body,
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(
              'Keep delivery',
              style: context.text.labelBold
                  .copyWith(color: context.soma.textSecondary),
            ),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(
              'Cancel delivery',
              style: context.text.labelBold.copyWith(color: context.soma.danger),
            ),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;

    setState(() => _busy = true);
    try {
      await ref
          .read(deliveryRepositoryProvider)
          .cancelDelivery(widget.deliveryId);
      // The WS pushes 'cancelled', re-rendering to the terminal state.
    } catch (error) {
      if (mounted) {
        showErrorSnack(context, error);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return TextButton(
      onPressed: _busy ? null : _cancel,
      child: _busy
          ? SizedBox(
              height: 18,
              width: 18,
              child: CircularProgressIndicator(
                strokeWidth: 2,
                color: context.soma.danger,
              ),
            )
          : Text(
              'Cancel delivery',
              style: context.text.label
                  .copyWith(color: context.soma.danger, fontWeight: FontWeight.w700),
            ),
    );
  }
}

/// A compact badge telling the user whether live tracking is connected. Colour
/// is never the only signal — each state carries its own label, so it reads for
/// colour-blind users and in bright daylight alike.
/// Renders one or two expanding rings behind [child] while [active] — the
/// "searching" radar for the find-a-rider state. Static under reduced motion.
class _Loading extends StatelessWidget {
  const _Loading();

  @override
  Widget build(BuildContext context) => Scaffold(
    body: Stack(
      children: [
        Center(
          child: CircularProgressIndicator(color: context.soma.primary),
        ),
        _CloseOverlay(onTap: () => TrackingScreen._exit(context)),
      ],
    ),
  );
}

/// Shown when the delivery details can't be fetched (most often a dropped or
/// slow connection). Names the problem plainly and offers a way back, rather
/// than dumping a raw exception on the user.
class _ErrorView extends StatelessWidget {
  const _ErrorView({
    required this.message,
    required this.onRetry,
    required this.onClose,
  });

  final String message;
  final VoidCallback onRetry;
  final VoidCallback onClose;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: Stack(
      children: [
        _errorBody(context),
        _CloseOverlay(onTap: onClose),
      ],
    ),
  );

  Widget _errorBody(BuildContext context) => SafeArea(
      child: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 64,
                height: 64,
                decoration: BoxDecoration(
                  color: context.soma.surfaceRaised,
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  Icons.wifi_off_rounded,
                  color: context.soma.textSecondary,
                  size: 28,
                ),
              ),
              const SizedBox(height: 18),
              Text(
                "Couldn't load your delivery",
                textAlign: TextAlign.center,
                style: context.text.h3,
              ),
              const SizedBox(height: 8),
              Text(
                message,
                textAlign: TextAlign.center,
                style: context.text.body,
              ),
              const SizedBox(height: 24),
              PrimaryButton(label: 'Try again', onPressed: onRetry),
            ],
          ),
        ),
      ),
    );
}
