import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../domain/payment_method.dart';
import 'payment_methods_controller.dart';
import '../../../core/theme/palette.dart';

/// Add a Mobile Money account: network, phone number and registered name.
class AddPaymentMethodScreen extends ConsumerStatefulWidget {
  const AddPaymentMethodScreen({super.key});

  @override
  ConsumerState<AddPaymentMethodScreen> createState() =>
      _AddPaymentMethodScreenState();
}

class _AddPaymentMethodScreenState
    extends ConsumerState<AddPaymentMethodScreen> {
  MomoProvider _provider = MomoProvider.mtn;
  final _phone = TextEditingController();
  final _name = TextEditingController();
  bool _makeDefault = false;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _phone.dispose();
    _name.dispose();
    super.dispose();
  }

  bool get _valid =>
      _phone.text.trim().replaceAll(RegExp(r'\D'), '').length >= 9 &&
      _name.text.trim().isNotEmpty;

  Future<void> _save() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(paymentMethodsApiProvider).create(
            provider: _provider,
            phone: _phone.text.trim(),
            accountName: _name.text.trim(),
            isDefault: _makeDefault,
          );
      ref.invalidate(paymentMethodsProvider);
      if (mounted) context.pop();
    } catch (error) {
      if (mounted) setState(() => _error = asApiException(error).message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        backgroundColor: context.soma.surface,
        elevation: 0,
        leading: IconButton(
          icon: Icon(Icons.arrow_back, color: context.soma.ink),
          onPressed: () => context.pop(),
        ),
        title: Text('Add Mobile Money', style: context.text.h3),
      ),
      backgroundColor: context.soma.surface,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(22, 8, 22, 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: ListView(
                  children: [
                    Text('Network', style: context.text.labelBold),
                    const SizedBox(height: 10),
                    for (final provider in MomoProvider.values)
                      _ProviderOption(
                        provider: provider,
                        selected: _provider == provider,
                        onTap: () => setState(() => _provider = provider),
                      ),
                    const SizedBox(height: 14),
                    Text('Phone number', style: context.text.labelBold),
                    const SizedBox(height: 8),
                    TextField(
                      controller: _phone,
                      keyboardType: TextInputType.phone,
                      onChanged: (_) => setState(() {}),
                      style: context.text.label,
                      decoration: _fieldDecoration('e.g. 024 123 4567'),
                    ),
                    const SizedBox(height: 14),
                    Text('Account name', style: context.text.labelBold),
                    const SizedBox(height: 8),
                    TextField(
                      controller: _name,
                      textCapitalization: TextCapitalization.words,
                      onChanged: (_) => setState(() {}),
                      style: context.text.label,
                      decoration:
                          _fieldDecoration('Name registered with the network'),
                    ),
                    const SizedBox(height: 8),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      activeThumbColor: context.soma.primary,
                      title: Text('Use as default', style: context.text.label),
                      value: _makeDefault,
                      onChanged: (v) => setState(() => _makeDefault = v),
                    ),
                  ],
                ),
              ),
              if (_error != null) ...[
                Text(_error!,
                    style: context.text.small.copyWith(color: context.soma.danger)),
                const SizedBox(height: 10),
              ],
              PrimaryButton(
                label: 'Save account',
                busy: _busy,
                onPressed: _valid ? _save : null,
              ),
            ],
          ),
        ),
      ),
    );
  }

  InputDecoration _fieldDecoration(String hint) => InputDecoration(
        hintText: hint,
        hintStyle: context.text.label.copyWith(color: context.soma.textMuted),
        filled: true,
        fillColor: context.soma.bgSofter,
        contentPadding:
            const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
          borderSide: BorderSide.none,
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
          borderSide: BorderSide(color: context.soma.primary, width: 1.5),
        ),
      );
}

class _ProviderOption extends StatelessWidget {
  const _ProviderOption({
    required this.provider,
    required this.selected,
    required this.onTap,
  });

  final MomoProvider provider;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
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
                color: selected ? context.soma.primary : context.soma.textSecondary,
                size: 20,
              ),
              const SizedBox(width: 12),
              Expanded(child: Text(provider.label, style: context.text.label)),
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
