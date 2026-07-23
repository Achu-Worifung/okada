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

  /// A photo-verified delivery at its final leg needs a proof photo before it
  /// can be completed — the action becomes "Add proof photo" until one exists.
  bool get _needsProofFirst =>
      _delivery.status == DeliveryStatus.inTransit &&
      _delivery.verificationMethod == DeliveryVerification.photo &&
      !_delivery.proofUploaded;

  DeliveryStatus? get _next => switch (_delivery.status) {
        DeliveryStatus.accepted => DeliveryStatus.pickedUp,
        DeliveryStatus.pickedUp => DeliveryStatus.inTransit,
        DeliveryStatus.inTransit => DeliveryStatus.delivered,
        _ => null,
      };

  String get _actionLabel => switch (_delivery.status) {
        DeliveryStatus.accepted => 'Confirm pickup',
        DeliveryStatus.pickedUp => 'Start delivery',
        DeliveryStatus.inTransit => 'Complete delivery',
        _ => 'Done',
      };

  ({String title, String subtitle}) get _copy => switch (_delivery.status) {
        DeliveryStatus.accepted => (
          title: 'Head to pickup',
          subtitle: _delivery.pickupAddress,
        ),
        DeliveryStatus.pickedUp => (
          title: 'Deliver the package',
          subtitle: _delivery.dropoffAddress,
        ),
        DeliveryStatus.inTransit => (
          title: 'On the way',
          subtitle: 'To ${_delivery.recipientName}',
        ),
        _ => (title: 'Delivered', subtitle: 'Nice work — job complete.'),
      };

  Future<void> _advance() async {
    final next = _next;
    if (next == null || _busy) return;

    // Completing an OTP delivery: collect the recipient's code first.
    String? code;
    if (next == DeliveryStatus.delivered &&
        _delivery.verificationMethod == DeliveryVerification.otp) {
      code = await _promptForCode();
      if (code == null) return; // cancelled
    }

    setState(() => _busy = true);
    try {
      final updated =
          await ref.read(riderApiProvider).advance(_delivery.id, next, code: code);
      if (mounted) setState(() => _delivery = updated);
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

  Future<String?> _promptForCode() {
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
              'Ask ${_delivery.recipientName} for the 4-digit code we texted them.',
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
    if (_busy) return;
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
      final updated = await ref
          .read(riderApiProvider)
          .uploadProof(_delivery.id, bytes: bytes, filename: shot.name);
      if (mounted) setState(() => _delivery = updated);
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
    final delivered = _delivery.status == DeliveryStatus.delivered;
    final copy = _copy;

    return Scaffold(
      body: Stack(
        children: [
          Positioned.fill(
            child: SomaMap(
              pickup: LatLng(_delivery.pickupLat, _delivery.pickupLng),
              dropoff: LatLng(_delivery.dropoffLat, _delivery.dropoffLng),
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
                      _JobFacts(delivery: _delivery),
                      if (_delivery.verificationMethod != DeliveryVerification.none &&
                          !delivered) ...[
                        const SizedBox(height: 12),
                        _VerificationHint(
                          method: _delivery.verificationMethod,
                          proofUploaded: _delivery.proofUploaded,
                        ),
                      ],
                      const SizedBox(height: 16),
                      if (delivered)
                        PrimaryButton(
                          label: 'Finish',
                          onPressed: () => context.go('/rider'),
                        )
                      else if (_needsProofFirst)
                        PrimaryButton(
                          label: 'Add proof photo',
                          busy: _busy,
                          onPressed: _captureProof,
                        )
                      else
                        PrimaryButton(
                          label: _actionLabel,
                          busy: _busy,
                          onPressed: _advance,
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
  const _JobFacts({required this.delivery});

  final Delivery delivery;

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
                  delivery.recipientName,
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
              if (delivery.recipientPhone.isNotEmpty) ...[
                const SizedBox(width: 12),
                _CallRecipientButton(phone: delivery.recipientPhone),
              ],
            ],
          ),
          const Divider(height: 20, color: SomaColors.border),
          Row(
            children: [
              Text('You earn', style: SomaText.label),
              const Spacer(),
              Text(money(delivery.fare.totalFare), style: SomaText.titleM),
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
