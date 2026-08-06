import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../domain/verification.dart';
import 'verification_controller.dart';
import '../../../core/theme/palette.dart';

/// Rider verification: upload the required documents and track their review.
/// Approval here is what unlocks going online (enforced on the backend too).
class VerificationScreen extends ConsumerStatefulWidget {
  const VerificationScreen({super.key});

  @override
  ConsumerState<VerificationScreen> createState() => _VerificationScreenState();
}

class _VerificationScreenState extends ConsumerState<VerificationScreen> {
  final _picker = ImagePicker();
  final _uploading = <DocType>{};

  Future<void> _pickAndUpload(DocType type) async {
    if (_uploading.contains(type)) return;
    final source = await _chooseSource();
    if (source == null) return;

    XFile? picked;
    try {
      picked = await _picker.pickImage(source: source, imageQuality: 85);
    } catch (_) {
      if (mounted) _snack('Could not open the camera or gallery.');
      return;
    }
    if (picked == null) return;

    setState(() => _uploading.add(type));
    try {
      final bytes = await picked.readAsBytes();
      await ref.read(verificationApiProvider).upload(
            type,
            bytes: bytes,
            filename: picked.name,
          );
      ref.invalidate(verificationProvider);
    } catch (error) {
      if (mounted) _snack(asApiException(error).message);
    } finally {
      if (mounted) setState(() => _uploading.remove(type));
    }
  }

  Future<ImageSource?> _chooseSource() {
    return showModalBottomSheet<ImageSource>(
      context: context,
      backgroundColor: context.soma.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const SizedBox(height: 8),
            ListTile(
              leading: Icon(Icons.camera_alt_outlined,
                  color: context.soma.primary),
              title: Text('Take a photo', style: context.text.label),
              onTap: () => Navigator.pop(context, ImageSource.camera),
            ),
            ListTile(
              leading: Icon(Icons.photo_library_outlined,
                  color: context.soma.primary),
              title: Text('Choose from gallery', style: context.text.label),
              onTap: () => Navigator.pop(context, ImageSource.gallery),
            ),
            const SizedBox(height: 8),
          ],
        ),
      ),
    );
  }

  void _snack(String message) => ScaffoldMessenger.of(context)
      .showSnackBar(SnackBar(content: Text(message)));

  @override
  Widget build(BuildContext context) {
    final async = ref.watch(verificationProvider);
    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 6, 22, 0),
              child: Row(
                children: [
                  const SomaBackButton(),
                  const SizedBox(width: 14),
                  Text('Get verified', style: context.text.h3),
                ],
              ),
            ),
            Expanded(
              child: async.when(
                loading: () => Center(
                  child: CircularProgressIndicator(color: context.soma.primary),
                ),
                error: (_, __) => _ErrorState(
                  onRetry: () => ref.invalidate(verificationProvider),
                ),
                data: (v) => ListView(
                  padding: const EdgeInsets.fromLTRB(22, 18, 22, 28),
                  children: [
                    _StatusBanner(status: v.status),
                    const SizedBox(height: 20),
                    Text('Your documents', style: context.text.labelBold),
                    const SizedBox(height: 4),
                    for (final type in v.required)
                      _DocumentRow(
                        type: type,
                        document: v.docFor(type),
                        busy: _uploading.contains(type),
                        onTap: () => _pickAndUpload(type),
                      ),
                    const SizedBox(height: 16),
                    Text(
                      'We use these to confirm your identity and that you can '
                      'legally ride. Reviews usually take under a day.',
                      style: context.text.caption,
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _StatusBanner extends StatelessWidget {
  const _StatusBanner({required this.status});

  final VerificationStatus status;

  @override
  Widget build(BuildContext context) {
    final (color, tint, icon, title, body) = switch (status) {
      VerificationStatus.approved => (
          context.soma.primary,
          context.soma.primaryTint,
          Icons.verified,
          "You're verified",
          'You can go online and start accepting deliveries.',
        ),
      VerificationStatus.pending => (
          context.soma.textSecondary,
          context.soma.bgSofter,
          Icons.hourglass_top,
          'Under review',
          "All documents are in. We'll let you know once they're approved.",
        ),
      VerificationStatus.actionNeeded => (
          context.soma.danger,
          context.soma.dangerTint,
          Icons.error_outline,
          'Action needed',
          'A document was rejected. Re-upload the ones marked below.',
        ),
      VerificationStatus.incomplete => (
          context.soma.textSecondary,
          context.soma.bgSofter,
          Icons.upload_file_outlined,
          'Upload your documents',
          'Submit the documents below to get verified as a rider.',
        ),
    };

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: tint,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: color, size: 24),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title,
                    style: context.text.labelBold.copyWith(color: context.soma.ink)),
                const SizedBox(height: 3),
                Text(body, style: context.text.caption),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _DocumentRow extends StatelessWidget {
  const _DocumentRow({
    required this.type,
    required this.document,
    required this.busy,
    required this.onTap,
  });

  final DocType type;
  final RiderDocument? document;
  final bool busy;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final status = document?.status;
    final expiresAt = document?.expiresAt;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        onTap: busy ? null : onTap,
        child: Row(
          children: [
            Container(
              width: 42,
              height: 42,
              decoration: BoxDecoration(
                color: context.soma.bgSofter,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Icon(type.icon, size: 20, color: context.soma.textSecondary),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(type.label, style: context.text.label),
                  const SizedBox(height: 2),
                  Text(
                    status == DocStatus.rejected && document?.note != null
                        ? document!.note!
                        : type.hint,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.small.copyWith(
                      color: status == DocStatus.rejected
                          ? context.soma.danger
                          : context.soma.textSecondary,
                    ),
                  ),
                  if (expiresAt != null && status == DocStatus.approved) ...[
                    const SizedBox(height: 3),
                    _ExpiryLine(expiresAt: expiresAt),
                  ],
                ],
              ),
            ),
            const SizedBox(width: 10),
            _Trailing(status: status, busy: busy),
          ],
        ),
      ),
    );
  }
}

const _months = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', //
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
];

/// "Expires 5 Aug 2026" under an approved document — turns red once it's within
/// the renewal window (or already past), the same nudge the reminder job sends.
class _ExpiryLine extends StatelessWidget {
  const _ExpiryLine({required this.expiresAt});

  final DateTime expiresAt;

  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    final d = expiresAt.toLocal();
    final date = '${d.day} ${_months[d.month - 1]} ${d.year}';
    final expired = !expiresAt.isAfter(now);
    final soon = expiresAt.difference(now).inDays <= 30;
    final urgent = expired || soon;
    return Row(
      children: [
        Icon(
          expired ? Icons.error_outline : Icons.event_outlined,
          size: 13,
          color: urgent ? context.soma.danger : context.soma.textMuted,
        ),
        const SizedBox(width: 4),
        Text(
          expired ? 'Expired $date' : 'Expires $date',
          style: context.text.small.copyWith(
            color: urgent ? context.soma.danger : context.soma.textMuted,
            fontWeight: FontWeight.w600,
          ),
        ),
      ],
    );
  }
}

/// The right-hand affordance: a spinner while uploading, a status pill once a
/// document exists, or an "Upload" prompt when nothing's been submitted.
class _Trailing extends StatelessWidget {
  const _Trailing({required this.status, required this.busy});

  final DocStatus? status;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    if (busy) {
      return SizedBox(
        width: 18,
        height: 18,
        child: CircularProgressIndicator(strokeWidth: 2, color: context.soma.primary),
      );
    }
    final (color, label, icon) = switch (status) {
      DocStatus.approved => (context.soma.primary, 'Approved', Icons.check_circle),
      DocStatus.pending => (context.soma.textSecondary, 'In review', Icons.schedule),
      DocStatus.rejected => (context.soma.danger, 'Re-upload', Icons.refresh),
      null => (context.soma.primary, 'Upload', Icons.add),
    };
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 16, color: color),
        const SizedBox(width: 5),
        Text(
          label,
          style: context.text.small.copyWith(color: color, fontWeight: FontWeight.w700),
        ),
      ],
    );
  }
}

class _ErrorState extends StatelessWidget {
  const _ErrorState({required this.onRetry});

  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text("Couldn't load verification.", style: context.text.body),
          const SizedBox(height: 10),
          TextButton(
            onPressed: onRetry,
            child: Text('Try again',
                style: context.text.labelBold.copyWith(color: context.soma.primary)),
          ),
        ],
      ),
    );
  }
}
