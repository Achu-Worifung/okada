import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_map.dart';
import '../../verification/domain/verification.dart';
import '../../verification/presentation/verification_controller.dart';
import '../domain/rider_offer.dart';
import 'demand_controller.dart';
import 'rider_controller.dart';
import 'rider_offer_sheet.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/error_snack.dart';
import '../../auth/domain/auth_entities.dart';
import '../../auth/presentation/auth_controller.dart';

/// Rider home (screens 13–16): go online to receive job offers. Incoming offers
/// surface as a countdown sheet; accepting opens the active-job screen.
class RiderHomeScreen extends ConsumerStatefulWidget {
  const RiderHomeScreen({super.key});

  @override
  ConsumerState<RiderHomeScreen> createState() => _RiderHomeScreenState();
}

class _RiderHomeScreenState extends ConsumerState<RiderHomeScreen>
    with WidgetsBindingObserver {
  bool _offerShowing = false;
  bool _onJob = false;
  String? _activeDeliveryId;

  /// True until [_resumeActiveJob] has learned whether a job is in progress.
  /// Starts true because that check kicks off in [initState]; while it's
  /// unresolved we treat the rider as possibly-on-a-delivery.
  bool _resumingJob = true;

  /// The rider is on (or being resumed into) a delivery — the point at which
  /// switching to Sender mode would abandon live work, so the switch is locked.
  bool get _onDelivery => _onJob || _resumingJob;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    // A cold restart (or just navigating back here) loses whatever job the
    // rider was on mid-delivery — resume it instead of stranding them offline.
    _resumeActiveJob();
    // A force-kill also loses the in-memory "online" flag, though the backend
    // may still have this rider online within the offer grace window. Re-sync so
    // presence heartbeats resume and the offer socket reconnects, rather than
    // showing "offline" and quietly dropping offers until a manual toggle.
    ref.read(riderControllerProvider.notifier).restoreOnlineIfActive();
    // The accept sheet is normally driven by a live /ws/rider frame, but a
    // notification tap can land here after that frame was published (or, on a
    // cold start, before the socket is even up). Ask the backend directly for
    // any outstanding offer so the sheet still appears — this is the fix for
    // taps that navigate here without the pop-up firing.
    _checkOutstandingOffer();
    // Re-check verification each time this screen appears (e.g. returning from
    // the upload flow), so the availability card reflects the latest state.
    Future.microtask(() {
      if (mounted) ref.invalidate(verificationProvider);
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Foregrounding via a notification tap can leave us on an already-mounted
    // rider screen, so initState won't re-run — re-check for a waiting offer on
    // every resume to close the tap/foreground race.
    if (state == AppLifecycleState.resumed) _checkOutstandingOffer();
  }

  /// Pull any offer the backend is still holding for this rider and present it,
  /// independent of the WebSocket. No-op when a sheet is already up or the rider
  /// is on a job; guarded so it can never double-present alongside a live frame.
  Future<void> _checkOutstandingOffer() async {
    if (_offerShowing || _onJob) return;
    try {
      final offer = await ref.read(riderApiProvider).currentOffer();
      if (offer == null || !mounted) return;
      _presentOffer(offer);
    } catch (_) {
      // No offer waiting, or a transient error — the live WS path still covers
      // the common case; nothing to surface here.
    }
  }

  Future<void> _resumeActiveJob() async {
    try {
      final delivery = await ref.read(riderApiProvider).getActiveJob();
      if (!mounted) return;
      // The question is answered now: either we're about to open a job screen,
      // or there's nothing to resume. Stop holding the mode switch closed on the
      // "still checking" account.
      setState(() => _resumingJob = false);
      if (delivery == null || _onJob) return;
      setState(() {
        _onJob = true;
        _activeDeliveryId = delivery.id;
      });
      await context.push('/rider/job/${delivery.id}', extra: delivery);
      if (!mounted) return;
      setState(() {
        _onJob = false;
        _activeDeliveryId = null;
      });
    } catch (_) {
      // No active job, or a transient error — nothing to resume into.
      if (mounted) setState(() => _resumingJob = false);
    }
  }

  /// Flip back to the sender side. Crucially, drop rider presence on the way
  /// out: this screen owns the offer socket, so once it's gone an "online"
  /// rider would keep heartbeating to dispatch while never seeing the offers it
  /// hands them. Going offline first keeps availability honest.
  Future<void> _switchToSenderMode() async {
    // The button is disabled during a delivery, but guard the action too so no
    // stray path can bounce a rider out of live work.
    if (_onDelivery) return;
    if (ref.read(riderControllerProvider).online) {
      await ref.read(riderControllerProvider.notifier).setOnline(false);
      if (!mounted) return;
      // If going offline failed, don't switch: dispatch would keep seeing the
      // rider as available while they're away in Sender mode. Surface the error
      // and let them retry rather than leaving them silently phantom-online.
      final rider = ref.read(riderControllerProvider);
      if (rider.online || rider.error != null) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(rider.error ?? "Couldn't go offline. Try again.")),
        );
        return;
      }
    }
    // Persist the mode flip, not just the navigation. Role *is* the app's mode
    // (see the router redirect): if we only pushed to /home the user would stay
    // a rider everywhere that reads role — Account would still show "Rider", and
    // a relaunch would bounce them straight back here — leaving the confusing
    // double-toggle as the only way back. If the update fails, surface it (with
    // retry) and stay put rather than stranding them half-switched.
    try {
      await ref
          .read(authControllerProvider.notifier)
          .updateProfile(role: UserRole.sender);
    } catch (error) {
      if (!mounted) return;
      showErrorSnack(context, error, onRetry: _switchToSenderMode);
      return;
    }
    if (!mounted) return;
    context.go('/home');
  }

  void _handleStreamEvent(RiderStreamEvent event) {
    switch (event) {
      case RiderOffer offer:
        _handleOffer(offer);
      case RiderJobCancelled cancelled:
        _handleCancel(cancelled);
    }
  }

  void _handleOffer(RiderOffer offer) {
    // A live offer frame arrived — present it (the guard inside handles the
    // "one at a time / not over a job" rules).
    _presentOffer(offer);
  }

  void _handleCancel(RiderJobCancelled cancelled) {
    // Only relevant if it's the job we're currently on.
    if (!_onJob || cancelled.deliveryId != _activeDeliveryId || !mounted) return;
    if (context.canPop()) context.pop();
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('The sender cancelled this delivery.')),
    );
  }

  Future<void> _presentOffer(RiderOffer offer) async {
    // One offer at a time, and never over an active job. Set the flag before
    // the first await so the live WS frame and the request-driven fetch can
    // never both open a sheet for the same offer.
    if (_offerShowing || _onJob || !mounted) return;
    _offerShowing = true;
    final result = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      isDismissible: false,
      enableDrag: false,
      backgroundColor: Colors.transparent,
      builder: (_) => RiderOfferSheet(offer: offer),
    );
    _offerShowing = false;
    if (!mounted) return;
    if (result == true) {
      await _accept(offer);
    } else if (result == false) {
      await _decline(offer);
    }
    // result == null → the offer timed out; dispatch will move on.
  }

  Future<void> _accept(RiderOffer offer) async {
    try {
      final delivery = await ref.read(riderApiProvider).acceptOffer(offer.deliveryId);
      if (!mounted) return;
      setState(() {
        _onJob = true;
        _activeDeliveryId = delivery.id;
      });
      await context.push('/rider/job/${delivery.id}', extra: delivery);
      if (!mounted) return;
      setState(() {
        _onJob = false;
        _activeDeliveryId = null;
      });
    } catch (error) {
      if (mounted) {
        showErrorSnack(context, error);
      }
    }
  }

  Future<void> _decline(RiderOffer offer) async {
    try {
      await ref.read(riderApiProvider).declineOffer(offer.deliveryId);
    } catch (_) {
      // Already reassigned or expired — nothing to do.
    }
  }

  @override
  Widget build(BuildContext context) {
    final rider = ref.watch(riderControllerProvider);
    final user = ref.watch(authControllerProvider).user;
    // React to each incoming offer or cancellation.
    ref.listen(riderStreamEventsProvider, (_, next) {
      next.whenData(_handleStreamEvent);
    });

    return Scaffold(
      body: Stack(
        children: [
          Positioned.fill(
            child: SomaMap(
              center: rider.location,
              // Where the platform's history says the work is. Empty while it
              // loads, when the rider switches the layer off, or in a place
              // with too little history to say anything.
              heatCells: ref.watch(demandHeatCellsProvider),
              // Clears the two pill rows, which already own this corner.
              recenterPadding: const EdgeInsets.only(top: 112, right: 18),
            ),
          ),
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(18, 10, 18, 0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      _PillButton(
                        icon: Icons.swap_horiz,
                        label: 'Sender mode',
                        // Locked while a delivery is in play (or one is still
                        // being resolved for resume) so a stray tap can't pull
                        // the rider out of an active job.
                        enabled: !_onDelivery,
                        onTap: _switchToSenderMode,
                      ),
                      _PillButton(
                        icon: Icons.payments_outlined,
                        label: 'Earnings',
                        onTap: () => context.push('/rider/earnings'),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  const _DemandControls(),
                ],
              ),
            ),
          ),
          Align(
            alignment: Alignment.bottomCenter,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const _DemandLegend(),
                _AvailabilityCard(
                  online: rider.online,
                  busy: rider.busy,
                  error: rider.error,
                  // The go-online gate is fail-closed: the card only offers "Go
                  // online" once this check confirms the rider is approved. The
                  // backend enforces the same rule, but never showing a control
                  // that would just bounce off a 403 is the honest version of it.
                  verification: ref.watch(verificationProvider),
                  // A banned rider is stopped ahead of everything else: the
                  // backend refuses to put them online, so the card says why
                  // rather than offering a control that can't work.
                  banned: user?.isBanned ?? false,
                  banReason: user?.banReason,
                  onToggle: () => ref
                      .read(riderControllerProvider.notifier)
                      .setOnline(!rider.online),
                  onGetVerified: () => context.push('/rider/verification'),
                  onRetryVerification: () => ref.invalidate(verificationProvider),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// The busy-areas controls: turn the overlay on or off, and choose which hour
/// it describes.
///
/// The hour selector is the half that answers "where should I be *later*". A
/// rider halfway through a drop-off doesn't need to know where the work is this
/// minute — they need to know where it will be when they're free.
class _DemandControls extends ConsumerWidget {
  const _DemandControls();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final enabled = ref.watch(demandOverlayEnabledProvider);
    final horizon = ref.watch(demandHorizonProvider);

    return Row(
      children: [
        _PillButton(
          icon: enabled ? Icons.local_fire_department : Icons.local_fire_department_outlined,
          label: 'Busy areas',
          selected: enabled,
          onTap: () => ref
              .read(demandOverlayEnabledProvider.notifier)
              .update((on) => !on),
        ),
        // The hour chips only mean anything while something is drawn.
        if (enabled) ...[
          const SizedBox(width: 8),
          Flexible(
            child: _HorizonChips(
              value: horizon,
              onChanged: (hours) =>
                  ref.read(demandHorizonProvider.notifier).state = hours,
            ),
          ),
        ],
      ],
    );
  }
}

/// Now / +1h / +2h, as one segmented control in the app's floating-chrome style.
class _HorizonChips extends StatelessWidget {
  const _HorizonChips({required this.value, required this.onChanged});

  final int value;
  final ValueChanged<int> onChanged;

  static const _options = <int, String>{0: 'Now', 1: '+1h', 2: '+2h'};

  @override
  Widget build(BuildContext context) {
    final palette = context.soma;
    return Material(
      color: palette.surface,
      borderRadius: BorderRadius.circular(30),
      child: Padding(
        padding: const EdgeInsets.all(3),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final entry in _options.entries)
              Semantics(
                button: true,
                selected: entry.key == value,
                child: InkWell(
                  borderRadius: BorderRadius.circular(30),
                  onTap: () => onChanged(entry.key),
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 150),
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    decoration: BoxDecoration(
                      color: entry.key == value
                          ? palette.primaryTint
                          : Colors.transparent,
                      borderRadius: BorderRadius.circular(30),
                    ),
                    child: Text(
                      entry.value,
                      style: context.text.labelBold.copyWith(
                        color: entry.key == value
                            ? palette.primaryTextOnTint
                            : palette.textSecondary,
                      ),
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// Explains the shading, and says which hour it is for.
///
/// Also carries the empty case, which is the one that would otherwise look like
/// a bug: a new city has no history for months, and an overlay that silently
/// draws nothing is indistinguishable from an overlay that is broken.
class _DemandLegend extends ConsumerWidget {
  const _DemandLegend();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!ref.watch(demandOverlayEnabledProvider)) {
      return const SizedBox.shrink();
    }
    final heatmap = ref.watch(demandHeatmapProvider).valueOrNull;
    // Nothing at all yet — the first fetch is still in flight. Say nothing
    // rather than flashing "no history" at a rider who has plenty.
    if (heatmap == null) return const SizedBox.shrink();

    final palette = context.soma;
    final horizon = ref.watch(demandHorizonProvider);
    return Padding(
      padding: const EdgeInsets.only(bottom: 10, left: 18, right: 18),
      child: Material(
        color: palette.surface,
        borderRadius: BorderRadius.circular(30),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          child: heatmap.isEmpty
              ? Text(
                  'Not enough history for this hour yet.',
                  style: context.text.small.copyWith(color: palette.textSecondary),
                )
              : Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      horizon == 0
                          ? 'Busy now'
                          : 'Busy at ${_hourLabel(heatmap.slotAt)}',
                      style: context.text.labelBold,
                    ),
                    const SizedBox(width: 10),
                    // Quiet → busy, in the same tint the map paints with.
                    for (final alpha in const [0.12, 0.27, 0.42])
                      Container(
                        width: 16,
                        height: 10,
                        margin: const EdgeInsets.only(right: 3),
                        decoration: BoxDecoration(
                          color: palette.primary.withValues(alpha: alpha),
                          borderRadius: BorderRadius.circular(2),
                        ),
                      ),
                  ],
                ),
        ),
      ),
    );
  }

  /// The slot's hour on the clock the rider reads, e.g. "18:00".
  static String _hourLabel(DateTime at) =>
      '${at.hour.toString().padLeft(2, '0')}:00';
}

/// What the go-online area should offer an offline rider, resolved from the
/// verification check. The gate is fail-closed: [approved] — the only state
/// that surfaces "Go online" — is reached only once the backend confirms the
/// rider is verified. While the check is loading ([checking]) or it failed
/// ([checkFailed]) the card never offers to put them on the road.
enum _RiderGate { approved, mustVerify, checking, checkFailed }

class _AvailabilityCard extends StatelessWidget {
  const _AvailabilityCard({
    required this.online,
    required this.busy,
    required this.error,
    required this.verification,
    required this.banned,
    required this.banReason,
    required this.onToggle,
    required this.onGetVerified,
    required this.onRetryVerification,
  });

  final bool online;
  final bool busy;
  final String? error;

  /// The rider's verification dashboard as it loads. Drives [_gate].
  final AsyncValue<Verification> verification;

  /// The account has been banned by an operator. Overrides the verification
  /// gate: a banned rider has no path online at all.
  final bool banned;
  final String? banReason;
  final VoidCallback onToggle;
  final VoidCallback onGetVerified;
  final VoidCallback onRetryVerification;

  /// Resolve the gate, preferring the last known value so a routine re-check
  /// (this screen re-fetches on every appearance) doesn't flash "checking" at
  /// an already-approved rider. Only a check with no value at all falls through
  /// to [_RiderGate.checkFailed] / [_RiderGate.checking].
  _RiderGate get _gate {
    final value = verification.valueOrNull;
    if (value != null) {
      return value.status.isApproved
          ? _RiderGate.approved
          : _RiderGate.mustVerify;
    }
    if (verification.hasError) return _RiderGate.checkFailed;
    return _RiderGate.checking;
  }

  /// A non-empty ban reason, or null — so the UI can fall back to a generic
  /// line when an operator banned without typing much.
  String? get _reason {
    final reason = banReason?.trim();
    return (reason == null || reason.isEmpty) ? null : reason;
  }

  String get _title {
    if (online) return "You're online";
    if (banned) return 'Rider access suspended';
    return switch (_gate) {
      _RiderGate.approved => "You're offline",
      _RiderGate.mustVerify => 'Verify to start',
      _RiderGate.checking => 'Getting you ready',
      _RiderGate.checkFailed => "Couldn't check verification",
    };
  }

  String get _subtitle {
    if (online) return 'Waiting for delivery requests…';
    if (banned) {
      return _reason ?? 'Your rider access is suspended. Contact support.';
    }
    return switch (_gate) {
      _RiderGate.approved => 'Go online to start receiving requests.',
      _RiderGate.mustVerify =>
        'Upload your documents to start accepting deliveries.',
      _RiderGate.checking => 'Checking your verification…',
      _RiderGate.checkFailed =>
        'We couldn’t confirm your verification. Tap retry.',
    };
  }

  @override
  Widget build(BuildContext context) {
    return Container(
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
                  _StatusDot(online: online),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(_title, style: context.text.h3),
                        const SizedBox(height: 2),
                        Text(_subtitle, style: context.text.caption),
                      ],
                    ),
                  ),
                ],
              ),
              if (error != null) ...[
                const SizedBox(height: 10),
                Text(
                  error!,
                  style: context.text.small.copyWith(color: context.soma.danger),
                ),
              ],
              const SizedBox(height: 16),
              _action(context),
            ],
          ),
        ),
      ),
    );
  }

  Widget _action(BuildContext context) {
    if (online) return _outlined(context, 'Go offline', busy ? null : onToggle);
    // Banned: no way online. An inert control makes that plain; the reason and
    // the "contact support" steer sit in the subtitle above.
    if (banned) return _outlined(context, 'Rider access suspended', null);
    return switch (_gate) {
      _RiderGate.approved =>
        PrimaryButton(label: 'Go online', busy: busy, onPressed: onToggle),
      _RiderGate.mustVerify => PrimaryButton(
          label: 'Get verified',
          trailingArrow: true,
          onPressed: onGetVerified,
        ),
      // Confirming approval is genuinely in flight, so the primary action is
      // present but inert with a spinner rather than tappable.
      _RiderGate.checking =>
        const PrimaryButton(label: 'Go online', busy: true, onPressed: null),
      _RiderGate.checkFailed => _outlined(context, 'Retry', onRetryVerification),
    };
  }

  Widget _outlined(BuildContext context, String label, VoidCallback? onPressed) {
    return OutlinedButton(
      onPressed: onPressed,
      style: OutlinedButton.styleFrom(
        minimumSize: const Size.fromHeight(52),
        side: BorderSide(color: context.soma.border, width: 1.5),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(SomaSpacing.radiusButton),
        ),
      ),
      child: Text(
        label,
        style: context.text.label.copyWith(
          color: context.soma.textSecondary,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}

class _StatusDot extends StatelessWidget {
  const _StatusDot({required this.online});

  final bool online;

  @override
  Widget build(BuildContext context) {
    final color = online ? context.soma.primary : context.soma.textSlate;
    return Container(
      width: 12,
      height: 12,
      decoration: BoxDecoration(
        color: color,
        shape: BoxShape.circle,
        boxShadow: online
            ? [BoxShadow(color: color.withValues(alpha: 0.4), blurRadius: 8, spreadRadius: 2)]
            : null,
      ),
    );
  }
}

class _PillButton extends StatelessWidget {
  const _PillButton({
    required this.icon,
    required this.label,
    required this.onTap,
    this.enabled = true,
    this.selected = false,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final bool enabled;

  /// Whether this pill toggles something that is currently *on*. Tints the fill
  /// and the content, so the busy-areas switch reads as a state rather than as
  /// one more thing to tap.
  final bool selected;

  @override
  Widget build(BuildContext context) {
    final palette = context.soma;
    final contentColor = !enabled
        ? palette.textSlate
        : selected
            ? palette.primaryTextOnTint
            : palette.ink;
    return Opacity(
      opacity: enabled ? 1 : 0.6,
      child: Material(
        color: selected ? palette.primaryTint : palette.surface,
        borderRadius: BorderRadius.circular(30),
        child: InkWell(
          borderRadius: BorderRadius.circular(30),
          // Null onTap makes the pill non-interactive (no ripple) while locked.
          onTap: enabled ? onTap : null,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(12, 9, 16, 9),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(icon, size: 18, color: contentColor),
                const SizedBox(width: 8),
                Text(label, style: context.text.labelBold.copyWith(color: contentColor)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
