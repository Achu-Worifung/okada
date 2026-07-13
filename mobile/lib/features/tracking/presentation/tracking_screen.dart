import 'package:collection/collection.dart';
import 'package:flutter/foundation.dart' show kReleaseMode;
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
import 'tracking_controller.dart';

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
      ),
      data: (delivery) {
        // Fall back to the fetched status until the first live message lands.
        final live = liveStatus.maybeWhen(
          data: (s) => s,
          orElse: () => null,
        );
        final status = live?.status ?? delivery.status;
        final connection = live?.connection ?? TrackingConnection.connecting;
        final delivered = status == DeliveryStatus.delivered;
        final packages = _mergeLivePackages(delivery.packages, live);
        // The map/status sheet centre on whichever item the rider is headed
        // to next; falls back to the first item before pickup.
        final activeDropoff = (packages.where((p) => p.status != PackageStatus.delivered)
                    .toList()
                  ..sort((a, b) => (a.stopsAway ?? 0).compareTo(b.stopsAway ?? 0)))
                .firstOrNull ??
            (packages.isNotEmpty ? packages.first : null);

        return Scaffold(
          body: Stack(
            children: [
              Positioned.fill(
                child: delivered || activeDropoff == null
                    ? const ColoredBox(color: SomaColors.primaryTint)
                    : SomaMap(
                        pickup: LatLng(
                          delivery.pickupLat,
                          delivery.pickupLng,
                        ),
                        dropoff: LatLng(
                          activeDropoff.dropoffLat,
                          activeDropoff.dropoffLng,
                        ),
                        riderProgress: _riderProgress(status),
                        riderLocation: live?.riderPosition,
                      ),
              ),
              Align(
                alignment: Alignment.bottomCenter,
                child: _StatusSheet(
                  delivery: delivery,
                  packages: packages,
                  status: status,
                  connection: connection,
                  onAdvance: () => _advance(ref, status, packages),
                  onDone: () => context.go('/home'),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  /// Merges any live per-package updates received over the WS on top of the
  /// last fetched package list, so "N stops away" moves in real time.
  List<Package> _mergeLivePackages(List<Package> packages, TrackingState? live) {
    if (live == null || live.packageUpdates.isEmpty) return packages;
    return packages.map((p) {
      final update = live.packageUpdates[p.id];
      if (update == null) return p;
      return p.copyWith(
        status: update.status,
        stopsAway: update.stopsAway,
        deliveredAt: update.deliveredAt,
      );
    }).toList();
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

  /// Once picked up, each press hands off the next undelivered item; the trip
  /// auto-completes once every package has been delivered.
  Future<void> _advance(
    WidgetRef ref,
    DeliveryStatus current,
    List<Package> packages,
  ) async {
    if (current == DeliveryStatus.pickedUp || current == DeliveryStatus.inTransit) {
      final next = nextUndeliveredPackage(packages);
      if (next == null) return;
      await ref.read(deliveryRepositoryProvider).deliverPackage(deliveryId, next.id);
      return;
    }
    final next = nextStatus(current);
    if (next == null) return;
    await ref.read(deliveryRepositoryProvider).advanceStatus(deliveryId, next);
    // The WS pushes the new status, which re-renders the screen.
  }
}

class _StatusSheet extends StatelessWidget {
  const _StatusSheet({
    required this.delivery,
    required this.packages,
    required this.status,
    required this.connection,
    required this.onAdvance,
    required this.onDone,
  });

  final Delivery delivery;
  final List<Package> packages;
  final DeliveryStatus status;
  final TrackingConnection connection;
  final VoidCallback onAdvance;
  final VoidCallback onDone;

  /// A short "who this is for" clause, used in copy — a name for a single
  /// item, a count for a multi-package trip.
  String get _recipientSummary {
    if (packages.isEmpty) return 'the recipient';
    if (packages.length == 1) return packages.first.recipientName;
    return '${packages.length} recipients';
  }

  ({String title, String subtitle, IconData icon}) get _copy => switch (status) {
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
          title: packages.length > 1 ? 'Packages picked up' : 'Package picked up',
          subtitle: packages.length > 1
              ? 'Your ${packages.length} items are now with the rider.'
              : 'Your package is now with the rider.',
          icon: Icons.inventory_2_outlined,
        ),
        DeliveryStatus.inTransit => (
          title: 'In transit',
          subtitle: 'On the way to $_recipientSummary.',
          icon: Icons.local_shipping_outlined,
        ),
        DeliveryStatus.delivered => (
          title: 'Delivered',
          subtitle: 'Delivered to $_recipientSummary. Thank you!',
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
                _DeliveredHeader(recipientName: _recipientSummary)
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
              _PackagesSummary(packages: packages, showProgress: !terminal),
              const SizedBox(height: 10),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                decoration: BoxDecoration(
                  color: SomaColors.bgSofter,
                  borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        packages.length > 1 ? 'Total fare' : 'Fare',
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
              const SizedBox(height: 16),
              if (delivered) ...[
                const _RiderRating(),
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

/// The Amazon-style per-item progress list: every package on the trip with
/// its own drop-off and a live "N stops away" / "Delivered" line, so a sender
/// with several items always knows exactly where *their* package is — even
/// while the trip overall is still in flight.
class _PackagesSummary extends StatelessWidget {
  const _PackagesSummary({required this.packages, required this.showProgress});

  final List<Package> packages;

  /// Whether to show live stop-progress (hidden once the trip is terminal —
  /// cancelled/expired trips have no meaningful "stops away").
  final bool showProgress;

  @override
  Widget build(BuildContext context) {
    if (packages.isEmpty) return const SizedBox.shrink();

    return Container(
      padding: const EdgeInsets.symmetric(vertical: 4, horizontal: 14),
      decoration: BoxDecoration(
        color: SomaColors.surface,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        border: Border.all(color: SomaColors.border, width: 1.5),
      ),
      child: Column(
        children: [
          for (var i = 0; i < packages.length; i++) ...[
            _PackageRow(package: packages[i], showProgress: showProgress),
            if (i != packages.length - 1)
              const Divider(height: 1, color: SomaColors.divider),
          ],
        ],
      ),
    );
  }
}

class _PackageRow extends StatelessWidget {
  const _PackageRow({required this.package, required this.showProgress});

  final Package package;
  final bool showProgress;

  @override
  Widget build(BuildContext context) {
    final delivered = package.status == PackageStatus.delivered;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Row(
        children: [
          Container(
            width: 30,
            height: 30,
            decoration: BoxDecoration(
              color: delivered ? SomaColors.primary : SomaColors.bgSoft,
              shape: BoxShape.circle,
            ),
            child: Icon(
              delivered ? Icons.check_rounded : Icons.inventory_2_outlined,
              size: 15,
              color: delivered ? Colors.white : SomaColors.textSlate,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  package.dropoffAddress,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: SomaText.label,
                ),
                Text(
                  package.recipientName,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: SomaText.caption,
                ),
              ],
            ),
          ),
          if (showProgress) ...[
            const SizedBox(width: 10),
            _ProgressChip(package: package),
          ],
        ],
      ),
    );
  }
}

/// The "1 stop away" pill — colour is never the only signal, so a delivered
/// item also swaps in a check glyph rather than relying on green alone.
class _ProgressChip extends StatelessWidget {
  const _ProgressChip({required this.package});

  final Package package;

  @override
  Widget build(BuildContext context) {
    final delivered = package.status == PackageStatus.delivered;
    final next = package.status == PackageStatus.inTransit && (package.stopsAway ?? 0) == 0;
    final (Color fg, Color bg) = delivered || next
        ? (SomaColors.primary, SomaColors.primaryTint)
        : (SomaColors.textMuted, SomaColors.bgSoft);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(999)),
      child: Text(
        package.progressLabel,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: SomaText.small.copyWith(color: fg, fontWeight: FontWeight.w700),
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

/// A quick, tactile rider rating for the delivered state. Captured locally for
/// now — wire to a rider-rating endpoint once the backend exposes one.
class _RiderRating extends StatefulWidget {
  const _RiderRating();

  @override
  State<_RiderRating> createState() => _RiderRatingState();
}

class _RiderRatingState extends State<_RiderRating> {
  int _rating = 0;

  @override
  Widget build(BuildContext context) {
    final rated = _rating > 0;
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
            rated ? 'Thanks — that helps riders.' : 'Rate your rider',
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
                  onTap: () => setState(() => _rating = i),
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
        return Stack(
          clipBehavior: Clip.none,
          alignment: Alignment.center,
          children: [
            _ring(t),
            _ring((t + 0.5) % 1),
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
  Widget build(BuildContext context) => const Scaffold(
    body: Center(child: CircularProgressIndicator(color: SomaColors.primary)),
  );
}

/// Shown when the delivery details can't be fetched (most often a dropped or
/// slow connection). Names the problem plainly and offers a way back, rather
/// than dumping a raw exception on the user.
class _ErrorView extends StatelessWidget {
  const _ErrorView({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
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
    ),
  );
}
