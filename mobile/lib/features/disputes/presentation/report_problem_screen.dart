import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/palette.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/app_text_field.dart';
import '../../../shared/widgets/error_snack.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../domain/dispute.dart';
import 'disputes_providers.dart';

/// Where a sender files a complaint about the rider on a delivery: pick a
/// reason, describe what happened, submit. An operator reviews it and can act
/// on the rider (up to a ban) from the admin console.
class ReportProblemScreen extends ConsumerStatefulWidget {
  const ReportProblemScreen({super.key, required this.deliveryId});

  final String deliveryId;

  @override
  ConsumerState<ReportProblemScreen> createState() =>
      _ReportProblemScreenState();
}

class _ReportProblemScreenState extends ConsumerState<ReportProblemScreen> {
  final _description = TextEditingController();
  DisputeReason? _reason;
  bool _busy = false;

  @override
  void dispose() {
    _description.dispose();
    super.dispose();
  }

  bool get _valid => _reason != null && _description.text.trim().isNotEmpty;

  Future<void> _submit() async {
    final reason = _reason;
    if (reason == null || _busy) return;
    setState(() => _busy = true);
    try {
      await ref.read(disputesApiProvider).open(
            deliveryId: widget.deliveryId,
            reason: reason,
            description: _description.text.trim(),
          );
      // Refresh the "already reported" state the tracking screen reads.
      ref.invalidate(myDisputesProvider);
      if (!mounted) return;
      final messenger = ScaffoldMessenger.of(context);
      messenger.hideCurrentSnackBar();
      messenger.showSnackBar(
        SnackBar(
          content: const Text(
            "Thanks — we've logged your report and our team will review it.",
          ),
          backgroundColor: context.soma.primary,
          behavior: SnackBarBehavior.floating,
        ),
      );
      context.pop(true);
    } catch (error) {
      if (mounted) showErrorSnack(context, error);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Padding(
              padding: EdgeInsets.fromLTRB(26, 6, 26, 0),
              child: SomaBackButton(),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(26, 24, 26, 26),
                children: [
                  Text('Report a problem', style: context.text.h1),
                  const SizedBox(height: 10),
                  Text(
                    'Tell us what went wrong with this delivery. Our team reviews '
                    'every report and follows up with the rider.',
                    style: context.text.body,
                  ),
                  const SizedBox(height: 14),
                  // What reporting actually does. This screen used to describe
                  // only the review, which left the two outcomes people care
                  // about — their money, and the rider's — to be discovered
                  // afterwards.
                  Container(
                    padding: const EdgeInsets.symmetric(
                      vertical: 12,
                      horizontal: 14,
                    ),
                    decoration: BoxDecoration(
                      color: context.soma.bgSofter,
                      borderRadius: BorderRadius.circular(
                        SomaSpacing.radiusField,
                      ),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Padding(
                          padding: const EdgeInsets.only(top: 1, right: 10),
                          child: Icon(
                            Icons.lock_clock_outlined,
                            size: 18,
                            color: context.soma.textSecondary,
                          ),
                        ),
                        Expanded(
                          child: Text(
                            "Reporting puts this delivery's fare on hold while "
                            'we look into it. If we find in your favour it goes '
                            'back to the way you paid; if not, it is released to '
                            'the rider. Either way we let you know.',
                            style: context.text.small.copyWith(
                              color: context.soma.textSecondary,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 26),
                  Text('What happened?', style: context.text.labelBold),
                  const SizedBox(height: 12),
                  for (final reason in DisputeReason.values) ...[
                    _ReasonTile(
                      reason: reason,
                      selected: _reason == reason,
                      onTap: () => setState(() => _reason = reason),
                    ),
                    const SizedBox(height: 10),
                  ],
                  const SizedBox(height: 16),
                  Text('Describe the issue', style: context.text.labelBold),
                  const SizedBox(height: 12),
                  AppTextField(
                    controller: _description,
                    hintText: 'Add any details that will help us look into it…',
                    keyboardType: TextInputType.multiline,
                    textCapitalization: TextCapitalization.sentences,
                    maxLines: 5,
                    onChanged: (_) => setState(() {}),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(26, 8, 26, 20),
              child: PrimaryButton(
                label: 'Submit report',
                busy: _busy,
                onPressed: _valid ? _submit : null,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ReasonTile extends StatelessWidget {
  const _ReasonTile({
    required this.reason,
    required this.selected,
    required this.onTap,
  });

  final DisputeReason reason;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final soma = context.soma;
    return Semantics(
      button: true,
      selected: selected,
      label: '${reason.label}. ${reason.hint}',
      excludeSemantics: true,
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        onTap: onTap,
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 140),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          decoration: BoxDecoration(
            color: selected ? soma.primaryTint : soma.bgSofter,
            borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
            border: Border.all(
              color: selected ? soma.primary : soma.border,
              width: selected ? 1.5 : 1,
            ),
          ),
          child: Row(
            children: [
              Icon(
                selected
                    ? Icons.radio_button_checked
                    : Icons.radio_button_unchecked,
                size: 22,
                color: selected ? soma.primary : soma.textMuted,
              ),
              const SizedBox(width: 13),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(reason.label, style: context.text.labelBold),
                    const SizedBox(height: 2),
                    Text(reason.hint, style: context.text.small),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
