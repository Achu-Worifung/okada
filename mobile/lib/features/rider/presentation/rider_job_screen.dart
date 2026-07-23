import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:image_picker/image_picker.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_map.dart';
import '../../booking/domain/entities.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import 'rider_controller.dart';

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
      if (mounted) setState(() => _delivery = updated);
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
      if (mounted) setState(() => _delivery = updated);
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
        backgroundColor: SomaColors.surface,
        title: Text('Delivery code', style: SomaText.h3),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Ask $recipientName for the 4-digit code we texted them.',
              style: SomaText.caption,
            ),
            const SizedBox(height: 14),
            TextField(
              controller: controller,
              autofocus: true,
              keyboardType: TextInputType.number,
              maxLength: 4,
              style: SomaText.h3,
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
                style: SomaText.labelBold.copyWith(color: SomaColors.textSecondary)),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, controller.text.trim()),
            child: Text('Confirm',
                style: SomaText.labelBold.copyWith(color: SomaColors.primary)),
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
      if (mounted) setState(() => _delivery = updated);
    } catch (error) {
      _showError(error);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _showError(Object error) {
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(asApiException(error).message)),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final delivered = _delivery.status == DeliveryStatus.delivered;
    final copy = _copy;
    // Navigate to the active leg's destination — the current waypoint while any
    // remain, otherwise the final drop.
    final stop = _currentStop;

    return Scaffold(
      body: Stack(
        children: [
          Positioned.fill(
            child: SomaMap(
              pickup: LatLng(_delivery.pickupLat, _delivery.pickupLng),
              dropoff: LatLng(
                stop?.dropoffLat ?? _delivery.dropoffLat,
                stop?.dropoffLng ?? _delivery.dropoffLng,
              ),
            ),
          ),
          Align(
            alignment: Alignment.bottomCenter,
            child: Container(
              width: double.infinity,
              decoration: const BoxDecoration(
                color: SomaColors.surface,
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
                                  ? SomaColors.primary
                                  : SomaColors.primaryTint,
                              borderRadius: BorderRadius.circular(13),
                            ),
                            child: Icon(
                              delivered ? Icons.check_rounded : Icons.two_wheeler,
                              color: delivered ? Colors.white : SomaColors.primary,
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
                      const SizedBox(height: 16),
                      _JobFacts(
                        recipientName: _targetName,
                        recipientPhone: _targetPhone,
                        earning: _delivery.fare.totalFare,
                      ),
                      if (_delivery.verificationMethod != DeliveryVerification.none &&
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
  });

  final String recipientName;
  final String recipientPhone;
  final double earning;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: SomaColors.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Column(
        children: [
          Row(
            children: [
              const Icon(Icons.person_outline, size: 18, color: SomaColors.textSecondary),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  recipientName,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: SomaText.label,
                ),
              ),
              Text(
                // Cash was retired — every booking is prepaid via Paystack.
                'Paid',
                style: SomaText.small,
              ),
              if (recipientPhone.isNotEmpty) ...[
                const SizedBox(width: 12),
                _CallRecipientButton(phone: recipientPhone),
              ],
            ],
          ),
          const Divider(height: 20, color: SomaColors.border),
          Row(
            children: [
              Text('You earn', style: SomaText.label),
              const Spacer(),
              Text(money(earning), style: SomaText.titleM),
            ],
          ),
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
    final color = done ? SomaColors.primary : SomaColors.textSecondary;
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: done ? SomaColors.primaryTint : SomaColors.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Row(
        children: [
          Icon(icon, size: 18, color: color),
          const SizedBox(width: 10),
          Expanded(child: Text(text, style: SomaText.caption)),
        ],
      ),
    );
  }
}

/// Opens the dialer with the recipient's number — for when the rider is at the
/// drop-off and needs to reach whoever is receiving the package.
class _CallRecipientButton extends StatelessWidget {
  const _CallRecipientButton({required this.phone});

  final String phone;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: 'Call recipient',
      child: InkWell(
        customBorder: const CircleBorder(),
        onTap: () => launchUrl(Uri(scheme: 'tel', path: phone)),
        child: Container(
          width: 38,
          height: 38,
          decoration: const BoxDecoration(
            color: SomaColors.primaryTint,
            shape: BoxShape.circle,
          ),
          child: const Icon(Icons.call, size: 18, color: SomaColors.primary),
        ),
      ),
    );
  }
}
