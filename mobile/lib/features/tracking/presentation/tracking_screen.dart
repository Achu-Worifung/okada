import 'dart:typed_data';

import 'package:flutter/foundation.dart' show kReleaseMode;
import 'package:intl/intl.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../shared/widgets/soma_map.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/booking_controller.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../../calls/presentation/masked_call.dart';
import 'tracking_controller.dart';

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
                    ? const ColoredBox(color: SomaColors.primaryTint)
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
              color: SomaColors.surface,
              borderRadius: BorderRadius.circular(12),
              elevation: 2,
              shadowColor: Colors.black26,
              child: InkWell(
                borderRadius: BorderRadius.circular(12),
                onTap: onTap,
                child: const SizedBox(
                  width: 44,
                  height: 44,
                  child: Icon(Icons.arrow_back, color: SomaColors.ink, size: 22),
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
        ? (SomaColors.primary, Colors.white)
        : (cancelled || expired)
            ? (SomaColors.dangerTint, SomaColors.danger)
            : (SomaColors.primaryTint, SomaColors.primary);

    return Container(
      width: double.infinity,
      decoration: const BoxDecoration(
        color: SomaColors.surface,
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
                  child: _ConnectionPill(connection: connection),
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
                    _PulseRings(
                      active: searching,
                      color: SomaColors.primary,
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
                          Text(copy.title, style: SomaText.h3),
                          const SizedBox(height: 2),
                          Text(
                            copy.subtitle,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: SomaText.caption,
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              if (!terminal) ...[
                const SizedBox(height: 18),
                _StatusTimeline(status: status),
              ],
              const SizedBox(height: 16),
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: SomaColors.bgSofter,
                  borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        delivery.dropoffAddress,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: SomaText.label,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Text(
                      money(delivery.fare.totalFare),
                      style: SomaText.titleM,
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
                      side: const BorderSide(
                        color: SomaColors.border,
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
                      style: SomaText.label.copyWith(
                        color: SomaColors.textSecondary,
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
          color: SomaColors.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        ),
        child: Row(
          children: [
            const CircleAvatar(
              radius: 18,
              backgroundColor: SomaColors.primaryTint,
              child: Icon(Icons.call, color: SomaColors.primary, size: 18),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Call your rider', style: SomaText.label),
                  const SizedBox(height: 2),
                  Text(
                    'Connects through a private number.',
                    style: SomaText.caption,
                  ),
                ],
              ),
            ),
            const Icon(Icons.chevron_right, color: SomaColors.textSecondary),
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
                        color: SomaColors.primary.withValues(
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
                decoration: const BoxDecoration(
                  color: SomaColors.primary,
                  shape: BoxShape.circle,
                ),
                child: const Icon(
                  Icons.check_rounded,
                  color: Colors.white,
                  size: 34,
                ),
              ),
            ),
          ),
          const SizedBox(height: 14),
          Text('Delivered!', style: SomaText.h1),
          const SizedBox(height: 4),
          Text(
            'Handed to ${widget.recipientName}. Nice one — thanks for '
            'sending with Soma.',
            textAlign: TextAlign.center,
            style: SomaText.body,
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
      loading: () => const SizedBox(
        height: 64,
        child: Center(
          child: CircularProgressIndicator(color: SomaColors.primary),
        ),
      ),
      error: (_, __) => const SizedBox.shrink(),
      data: (bytes) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Proof of delivery', style: SomaText.labelBold),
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
        color: SomaColors.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Drop-offs ($total)', style: SomaText.labelBold),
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
          SomaColors.primary,
          null,
          const Icon(Icons.check, size: 13, color: Colors.white),
        ),
      (_, true) => (
          SomaColors.primaryTint,
          SomaColors.primary,
          const Icon(Icons.two_wheeler, size: 13, color: SomaColors.primary),
        ),
      _ => (SomaColors.border, null, Text('$index', style: SomaText.small)),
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
                    style: SomaText.label,
                  ),
                  Text(
                    address,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: SomaText.small,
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
                style: SomaText.small.copyWith(
                  color: SomaColors.primary,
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
        style: SomaText.small
            .copyWith(color: SomaColors.primary, fontWeight: FontWeight.w700),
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
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(asApiException(error).message)),
        );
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
        color: SomaColors.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Column(
        children: [
          Text(
            _submitted ? 'Thanks — that helps riders.' : 'Rate your rider',
            style: SomaText.labelBold,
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
              color: filled ? SomaColors.primary : SomaColors.border,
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
  static const _danger = SomaColors.danger;
  bool _busy = false;

  Future<void> _cancel() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: SomaColors.surface,
        title: Text('Cancel this delivery?', style: SomaText.h3),
        content: Text(
          "Your rider will be released and the pickup called off. You won't "
          'be charged for a cancelled delivery.',
          style: SomaText.body,
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(
              'Keep delivery',
              style: SomaText.labelBold
                  .copyWith(color: SomaColors.textSecondary),
            ),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(
              'Cancel delivery',
              style: SomaText.labelBold.copyWith(color: _danger),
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
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(asApiException(error).message)),
        );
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
          ? const SizedBox(
              height: 18,
              width: 18,
              child: CircularProgressIndicator(strokeWidth: 2, color: _danger),
            )
          : Text(
              'Cancel delivery',
              style: SomaText.label
                  .copyWith(color: _danger, fontWeight: FontWeight.w700),
            ),
    );
  }
}

/// A compact badge telling the user whether live tracking is connected. Colour
/// is never the only signal — each state carries its own label, so it reads for
/// colour-blind users and in bright daylight alike.
class _ConnectionPill extends StatelessWidget {
  const _ConnectionPill({required this.connection});

  final TrackingConnection connection;

  @override
  Widget build(BuildContext context) {
    final (String label, Color fg, Color bg, Widget leading) =
        switch (connection) {
      TrackingConnection.live => (
        'Live',
        SomaColors.primary,
        SomaColors.primaryTint,
        const _LiveDot(color: SomaColors.primary),
      ),
      TrackingConnection.connecting || TrackingConnection.reconnecting => (
        'Reconnecting…',
        SomaColors.textSecondary,
        SomaColors.bgSoft,
        const SizedBox(
          width: 10,
          height: 10,
          child: CircularProgressIndicator(
            strokeWidth: 2,
            color: SomaColors.textSecondary,
          ),
        ),
      ),
      TrackingConnection.offline => (
        'Offline · retrying',
        SomaColors.danger,
        SomaColors.dangerTint,
        const _Dot(SomaColors.danger),
      ),
    };

    return Semantics(
      liveRegion: true,
      label: 'Tracking connection: $label',
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(999),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            leading,
            const SizedBox(width: 6),
            Text(
              label,
              style: SomaText.small.copyWith(
                color: fg,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Dot extends StatelessWidget {
  const _Dot(this.color);

  final Color color;

  @override
  Widget build(BuildContext context) => Container(
        width: 8,
        height: 8,
        decoration: BoxDecoration(color: color, shape: BoxShape.circle),
      );
}

/// A solid dot with a slow expanding halo — the visual heartbeat that says
/// tracking is genuinely live. Falls back to a static dot under reduced motion.
class _LiveDot extends StatefulWidget {
  const _LiveDot({required this.color});

  final Color color;

  @override
  State<_LiveDot> createState() => _LiveDotState();
}

class _LiveDotState extends State<_LiveDot>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1600),
  );

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.of(context).disableAnimations;
    if (reduceMotion) {
      _c.stop();
      return _Dot(widget.color);
    }
    if (!_c.isAnimating) _c.repeat();

    return SizedBox(
      width: 16,
      height: 16,
      child: AnimatedBuilder(
        animation: _c,
        builder: (context, child) {
          final t = _c.value;
          return Stack(
            alignment: Alignment.center,
            children: [
              Container(
                width: 8 + 8 * t,
                height: 8 + 8 * t,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: widget.color.withValues(alpha: (1 - t) * 0.35),
                ),
              ),
              child!,
            ],
          );
        },
        child: _Dot(widget.color),
      ),
    );
  }
}

/// Renders one or two expanding rings behind [child] while [active] — the
/// "searching" radar for the find-a-rider state. Static under reduced motion.
class _PulseRings extends StatefulWidget {
  const _PulseRings({
    required this.active,
    required this.color,
    required this.size,
    required this.child,
  });

  final bool active;
  final Color color;
  final double size;
  final Widget child;

  @override
  State<_PulseRings> createState() => _PulseRingsState();
}

class _PulseRingsState extends State<_PulseRings>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 2000),
  );

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  Widget _ring(double t) {
    final scale = 1 + 0.6 * t;
    return Container(
      width: widget.size * scale,
      height: widget.size * scale,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: widget.color.withValues(alpha: (1 - t) * 0.18),
      ),
    );
  }

  /// A ring painted as a zero-footprint overlay: `Positioned.fill` keeps it from
  /// contributing to the Stack's size, and `OverflowBox` lets it grow past the
  /// icon's bounds (with the Stack's `Clip.none`) without resizing anything.
  Widget _ringOverlay(double t) => Positioned.fill(
        child: Center(
          child: OverflowBox(
            maxWidth: double.infinity,
            maxHeight: double.infinity,
            child: _ring(t),
          ),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.of(context).disableAnimations;
    final on = widget.active && !reduceMotion;
    if (!on) {
      _c.stop();
      return widget.child;
    }
    if (!_c.isAnimating) _c.repeat();

    return AnimatedBuilder(
      animation: _c,
      builder: (context, child) {
        final t = _c.value;
        // Only `child` is a non-positioned member, so the Stack's footprint stays
        // fixed at the icon's size; the rings are overlays that spill out without
        // resizing the card as they pulse.
        return Stack(
          clipBehavior: Clip.none,
          alignment: Alignment.center,
          children: [
            _ringOverlay(t),
            _ringOverlay((t + 0.5) % 1),
            child!,
          ],
        );
      },
      child: widget.child,
    );
  }
}

class _StatusTimeline extends StatelessWidget {
  const _StatusTimeline({required this.status});

  final DeliveryStatus status;

  static const _steps = [
    DeliveryStatus.pending,
    DeliveryStatus.accepted,
    DeliveryStatus.pickedUp,
    DeliveryStatus.inTransit,
    DeliveryStatus.delivered,
  ];

  @override
  Widget build(BuildContext context) {
    final target = _steps.indexOf(status).clamp(0, _steps.length - 1).toDouble();
    final reduceMotion = MediaQuery.of(context).disableAnimations;

    return Semantics(
      label: 'Step ${target.toInt() + 1} of ${_steps.length}',
      child: TweenAnimationBuilder<double>(
        tween: Tween<double>(end: target),
        duration: Duration(milliseconds: reduceMotion ? 1 : 400),
        curve: Curves.easeOutCubic,
        builder: (context, value, _) => Row(
          children: [
            for (var i = 0; i < _steps.length; i++) ...[
              _TimelineDot(over: value - i),
              if (i != _steps.length - 1)
                Expanded(
                  child: _TimelineConnector(fill: (value - i).clamp(0.0, 1.0)),
                ),
            ],
          ],
        ),
      ),
    );
  }
}

class _TimelineDot extends StatelessWidget {
  const _TimelineDot({required this.over});

  /// Animated distance past this step: >= 0 reached, >= 1 completed.
  final double over;

  @override
  Widget build(BuildContext context) {
    final reached = over >= -0.01;
    final completed = over >= 1.0;
    return Container(
      width: 16,
      height: 16,
      decoration: BoxDecoration(
        color: reached ? SomaColors.primary : SomaColors.border,
        shape: BoxShape.circle,
      ),
      // A completed step carries a checkmark, not just colour, so progress is
      // legible without relying on the green fill alone.
      child: completed
          ? const Icon(Icons.check, size: 10, color: Colors.white)
          : null,
    );
  }
}

class _TimelineConnector extends StatelessWidget {
  const _TimelineConnector({required this.fill});

  final double fill;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 3,
      margin: const EdgeInsets.symmetric(horizontal: 2),
      decoration: BoxDecoration(
        color: SomaColors.border,
        borderRadius: BorderRadius.circular(2),
      ),
      child: FractionallySizedBox(
        alignment: Alignment.centerLeft,
        widthFactor: fill,
        child: Container(
          decoration: BoxDecoration(
            color: SomaColors.primary,
            borderRadius: BorderRadius.circular(2),
          ),
        ),
      ),
    );
  }
}

class _Loading extends StatelessWidget {
  const _Loading();

  @override
  Widget build(BuildContext context) => Scaffold(
    body: Stack(
      children: [
        const Center(
          child: CircularProgressIndicator(color: SomaColors.primary),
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
        _errorBody(),
        _CloseOverlay(onTap: onClose),
      ],
    ),
  );

  Widget _errorBody() => SafeArea(
      child: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 64,
                height: 64,
                decoration: const BoxDecoration(
                  color: SomaColors.bgSoft,
                  shape: BoxShape.circle,
                ),
                child: const Icon(
                  Icons.wifi_off_rounded,
                  color: SomaColors.textSecondary,
                  size: 28,
                ),
              ),
              const SizedBox(height: 18),
              Text(
                "Couldn't load your delivery",
                textAlign: TextAlign.center,
                style: SomaText.h3,
              ),
              const SizedBox(height: 8),
              Text(
                message,
                textAlign: TextAlign.center,
                style: SomaText.body,
              ),
              const SizedBox(height: 24),
              PrimaryButton(label: 'Try again', onPressed: onRetry),
            ],
          ),
        ),
      ),
    );
}
