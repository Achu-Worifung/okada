import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/utils/gh_phone.dart';
import '../../../shared/widgets/app_text_field.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../domain/entities.dart';
import 'booking_controller.dart';
import 'recipient_quick_fill.dart';
import '../../../core/theme/palette.dart';

/// Screen 06 — package size, contents and recipient.
class PackageScreen extends ConsumerStatefulWidget {
  const PackageScreen({super.key});

  @override
  ConsumerState<PackageScreen> createState() => _PackageScreenState();
}

class _PackageScreenState extends ConsumerState<PackageScreen> {
  PackageSize _size = PackageSize.small;
  DeliveryVerification _verification = DeliveryVerification.none;
  final _contents = TextEditingController();
  final _recipientName = TextEditingController();
  final _recipientPhone = TextEditingController();

  @override
  void initState() {
    super.initState();
    final draft = ref.read(bookingControllerProvider);
    _size = draft.packageSize;
    _verification = draft.verificationMethod;
    _contents.text = draft.packageDescription ?? '';
    _recipientName.text = draft.recipientName ?? '';
    _recipientPhone.text = draft.recipientPhone ?? '';
  }

  @override
  void dispose() {
    _contents.dispose();
    _recipientName.dispose();
    _recipientPhone.dispose();
    super.dispose();
  }

  bool get _valid =>
      _recipientName.text.trim().isNotEmpty &&
      _recipientPhone.text.trim().length >= 9;

  void _continue() {
    ref
        .read(bookingControllerProvider.notifier)
        .setPackage(
          size: _size,
          description: _contents.text.trim().isEmpty
              ? null
              : _contents.text.trim(),
          recipientName: _recipientName.text.trim(),
          recipientPhone: ghPhoneToE164(_recipientPhone.text),
        );
    ref
        .read(bookingControllerProvider.notifier)
        .setVerificationMethod(_verification);
    context.push('/book/stops');
  }

  @override
  Widget build(BuildContext context) {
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
                  Text('Package details', style: context.text.h3),
                ],
              ),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(22, 20, 22, 16),
                children: [
                  Text('Size', style: context.text.labelBold),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      for (final size in PackageSize.values) ...[
                        Expanded(
                          child: _SizeOption(
                            size: size,
                            selected: _size == size,
                            onTap: () => setState(() => _size = size),
                          ),
                        ),
                        if (size != PackageSize.large)
                          const SizedBox(width: 10),
                      ],
                    ],
                  ),
                  const SizedBox(height: 24),
                  Text('What are you sending?', style: context.text.labelBold),
                  const SizedBox(height: 10),
                  AppTextField(
                    controller: _contents,
                    hintText: 'e.g. Documents and a phone charger',
                    maxLines: 2,
                  ),
                  const SizedBox(height: 22),
                  Text("Who's receiving it?", style: context.text.labelBold),
                  const SizedBox(height: 10),
                  RecipientQuickFill(
                    onFill: (name, phoneDigits) => setState(() {
                      _recipientName.text = name;
                      _recipientPhone.text = phoneDigits;
                    }),
                  ),
                  const SizedBox(height: 10),
                  AppTextField(
                    controller: _recipientName,
                    hintText: 'Recipient name',
                    onChanged: (_) => setState(() {}),
                  ),
                  const SizedBox(height: 10),
                  AppTextField(
                    controller: _recipientPhone,
                    hintText: '20 987 6543',
                    keyboardType: TextInputType.phone,
                    onChanged: (_) => setState(() {}),
                    prefix: Padding(
                      padding: const EdgeInsets.only(left: 16, right: 8),
                      child: Text(
                        '+233',
                        style: context.text.label.copyWith(
                          color: context.soma.textSecondary,
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 24),
                  Text('Confirm delivery with', style: context.text.labelBold),
                  const SizedBox(height: 10),
                  for (final method in DeliveryVerification.values) ...[
                    _VerificationOption(
                      method: method,
                      selected: _verification == method,
                      onTap: () => setState(() => _verification = method),
                    ),
                    if (method != DeliveryVerification.values.last)
                      const SizedBox(height: 8),
                  ],
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 0, 22, 16),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (!_valid) ...[
                    Text(
                      "Add the recipient's name and phone number to continue.",
                      textAlign: TextAlign.center,
                      style: context.text.caption,
                    ),
                    const SizedBox(height: 10),
                  ],
                  PrimaryButton(
                    label: 'Continue',
                    trailingArrow: true,
                    onPressed: _valid ? _continue : null,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// A selectable row for one delivery-confirmation method (none / OTP / photo).
class _VerificationOption extends StatelessWidget {
  const _VerificationOption({
    required this.method,
    required this.selected,
    required this.onTap,
  });

  final DeliveryVerification method;
  final bool selected;
  final VoidCallback onTap;

  static const _icons = {
    DeliveryVerification.none: Icons.check_circle_outline,
    DeliveryVerification.otp: Icons.pin_outlined,
    DeliveryVerification.photo: Icons.photo_camera_outlined,
  };

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      selected: selected,
      // The hint is the part that explains the choice, so it belongs in the
      // announcement too — otherwise this reads as three bare nouns.
      label: '${method.label}. ${method.hint}',
      excludeSemantics: true,
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
          decoration: BoxDecoration(
            color: selected ? context.soma.primaryTint : context.soma.surface,
            borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
            border: Border.all(
              color: selected ? context.soma.primary : context.soma.border,
              width: 1.5,
            ),
          ),
          child: Row(
            children: [
              Icon(
                _icons[method],
                size: 22,
                color: selected ? context.soma.primary : context.soma.textSecondary,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(method.label, style: context.text.label),
                    const SizedBox(height: 2),
                    Text(method.hint, style: context.text.small),
                  ],
                ),
              ),
              if (selected)
                Icon(Icons.check_circle, size: 20, color: context.soma.primary),
            ],
          ),
        ),
      ),
    );
  }
}

class _SizeOption extends StatelessWidget {
  const _SizeOption({
    required this.size,
    required this.selected,
    required this.onTap,
  });

  final PackageSize size;
  final bool selected;
  final VoidCallback onTap;

  static const _icons = {
    PackageSize.small: Icons.description_outlined,
    PackageSize.medium: Icons.inbox_outlined,
    PackageSize.large: Icons.inventory_2_outlined,
  };

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      selected: selected,
      label: '${size.label} package',
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 6),
          decoration: BoxDecoration(
            color: selected ? context.soma.primaryTint : context.soma.surface,
            borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
            border: Border.all(
              color: selected ? context.soma.primary : context.soma.border,
              width: 1.5,
            ),
          ),
          child: Column(
            children: [
              // Check glyph on select — a non-colour cue so the choice reads for
              // colour-blind users, matching the schedule/payment selectors.
              Icon(
                selected ? Icons.check_circle : _icons[size],
                size: 26,
                color: selected ? context.soma.primary : context.soma.textSecondary,
              ),
              const SizedBox(height: 6),
              Text(
                size.label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: context.text.caption.copyWith(
                  color: context.soma.ink,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                size.hint,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: context.text.small,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
