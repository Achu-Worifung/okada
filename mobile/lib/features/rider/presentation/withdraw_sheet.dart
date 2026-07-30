import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../../payment_methods/domain/payment_method.dart';
import '../../payment_methods/presentation/payment_methods_controller.dart';
import 'rider_controller.dart';
import '../../../core/theme/palette.dart';

/// Opens the withdraw flow. Resolves to `true` when a payout was created,
/// so the caller can refresh balances.
Future<bool?> showWithdrawSheet(
  BuildContext context, {
  required double available,
}) {
  return showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    backgroundColor: context.soma.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
    ),
    builder: (context) => Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: _WithdrawSheet(available: available),
    ),
  );
}

class _WithdrawSheet extends ConsumerStatefulWidget {
  const _WithdrawSheet({required this.available});

  final double available;

  @override
  ConsumerState<_WithdrawSheet> createState() => _WithdrawSheetState();
}

class _WithdrawSheetState extends ConsumerState<_WithdrawSheet> {
  final _amount = TextEditingController();
  String? _methodId;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _amount.dispose();
    super.dispose();
  }

  double? get _parsedAmount {
    final value = double.tryParse(_amount.text.trim().replaceAll(',', '.'));
    if (value == null || value <= 0 || value > widget.available) return null;
    return value;
  }

  Future<void> _withdraw() async {
    final amount = _parsedAmount;
    final methodId = _methodId;
    if (amount == null || methodId == null) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(riderApiProvider).requestPayout(amount, methodId);
      if (!mounted) return;
      Navigator.of(context).pop(true);
    } catch (error) {
      if (mounted) setState(() => _error = asApiException(error).message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final methods = ref.watch(paymentMethodsProvider);

    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(22, 18, 22, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Withdraw earnings', style: context.text.h3),
            const SizedBox(height: 4),
            Text(
              'Up to ${money(widget.available)} — sent to your Mobile Money.',
              style: context.text.caption,
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _amount,
              autofocus: true,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              onChanged: (_) => setState(() {}),
              style: context.text.h3,
              decoration: InputDecoration(
                prefixText: 'GH₵ ',
                prefixStyle: context.text.h3,
                hintText: '0.00',
                hintStyle: context.text.h3.copyWith(color: context.soma.textMuted),
                filled: true,
                fillColor: context.soma.bgSofter,
                suffixIcon: TextButton(
                  onPressed: () {
                    _amount.text = widget.available.toStringAsFixed(2);
                    setState(() {});
                  },
                  child: Text(
                    'Max',
                    style: context.text.labelBold.copyWith(color: context.soma.primary),
                  ),
                ),
                contentPadding:
                    const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                  borderSide: BorderSide.none,
                ),
                focusedBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
                  borderSide:
                      BorderSide(color: context.soma.primary, width: 1.5),
                ),
              ),
            ),
            const SizedBox(height: 16),
            Text('Send to', style: context.text.labelBold),
            const SizedBox(height: 8),
            methods.when(
              loading: () => Padding(
                padding: EdgeInsets.all(12),
                child: Center(
                  child: CircularProgressIndicator(color: context.soma.primary),
                ),
              ),
              error: (e, _) => Text(
                asApiException(e).message,
                style: context.text.small.copyWith(color: context.soma.danger),
              ),
              data: (list) {
                if (list.isEmpty) return const _AddMethodPrompt();
                // Preselect the default (first — the API sorts default first).
                _methodId ??= list.first.id;
                return Column(
                  children: [
                    for (final m in list)
                      _MethodOption(
                        method: m,
                        selected: _methodId == m.id,
                        onTap: () => setState(() => _methodId = m.id),
                      ),
                  ],
                );
              },
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              Text(_error!,
                  style: context.text.small.copyWith(color: context.soma.danger)),
            ],
            const SizedBox(height: 16),
            PrimaryButton(
              label: 'Withdraw',
              busy: _busy,
              onPressed:
                  _parsedAmount != null && _methodId != null ? _withdraw : null,
            ),
          ],
        ),
      ),
    );
  }
}

class _MethodOption extends StatelessWidget {
  const _MethodOption({
    required this.method,
    required this.selected,
    required this.onTap,
  });

  final SavedPaymentMethod method;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
          decoration: BoxDecoration(
            color: selected ? context.soma.primaryTint : context.soma.surface,
            borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
            border: Border.all(
              color: selected ? context.soma.primary : context.soma.border,
              width: 1.5,
            ),
          ),
          child: Row(
            children: [
              Icon(
                Icons.phone_android,
                size: 20,
                color: selected ? context.soma.primary : context.soma.textSecondary,
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  '${method.provider.label} · ${method.phone}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: context.text.label,
                ),
              ),
              Icon(
                selected
                    ? Icons.radio_button_checked
                    : Icons.radio_button_unchecked,
                color: selected ? context.soma.primary : context.soma.textMuted,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _AddMethodPrompt extends StatelessWidget {
  const _AddMethodPrompt();

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'You need a Mobile Money account to receive your earnings.',
            style: context.text.caption,
          ),
          const SizedBox(height: 8),
          TextButton(
            style: TextButton.styleFrom(padding: EdgeInsets.zero),
            onPressed: () {
              Navigator.of(context).pop();
              context.push('/account/payment-methods/add');
            },
            child: Text(
              'Add Mobile Money account',
              style: context.text.labelBold.copyWith(color: context.soma.primary),
            ),
          ),
        ],
      ),
    );
  }
}
