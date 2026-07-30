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
import '../../../shared/widgets/skeleton.dart';

/// The user's saved Mobile Money accounts: list, set default, remove, add.
class PaymentMethodsScreen extends ConsumerWidget {
  const PaymentMethodsScreen({super.key});

  void _showSnack(BuildContext context, String message) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _delete(
    BuildContext context, WidgetRef ref, SavedPaymentMethod method,
  ) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: context.soma.surface,
        title: Text('Remove this account?', style: context.text.h3),
        content: Text(
          '${method.provider.label} — ${method.phone}. You can add it back '
          'any time.',
          style: context.text.body,
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text('Cancel',
                style: context.text.labelBold.copyWith(color: context.soma.textSecondary)),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text('Remove',
                style: context.text.labelBold.copyWith(color: context.soma.danger)),
          ),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await ref.read(paymentMethodsApiProvider).delete(method.id);
      ref.invalidate(paymentMethodsProvider);
    } catch (error) {
      if (context.mounted) _showSnack(context, asApiException(error).message);
    }
  }

  Future<void> _makeDefault(
    BuildContext context, WidgetRef ref, SavedPaymentMethod method,
  ) async {
    try {
      await ref.read(paymentMethodsApiProvider).setDefault(method.id);
      ref.invalidate(paymentMethodsProvider);
    } catch (error) {
      if (context.mounted) _showSnack(context, asApiException(error).message);
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final methods = ref.watch(paymentMethodsProvider);

    return Scaffold(
      appBar: AppBar(
        backgroundColor: context.soma.surface,
        elevation: 0,
        leading: IconButton(
          icon: Icon(Icons.arrow_back, color: context.soma.ink),
          onPressed: () => context.pop(),
        ),
        title: Text('Payment methods', style: context.text.h3),
      ),
      backgroundColor: context.soma.surface,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(22, 8, 22, 16),
          child: Column(
            children: [
              Expanded(
                child: methods.when(
                  loading: () => const SkeletonRows(count: 4),
                  error: (e, _) => Center(
                    child: Text(
                      asApiException(e).message,
                      style: context.text.small.copyWith(color: context.soma.danger),
                      textAlign: TextAlign.center,
                    ),
                  ),
                  data: (list) => list.isEmpty
                      ? const _EmptyState()
                      : ListView(
                          children: [
                            for (final m in list)
                              _MethodTile(
                                method: m,
                                onDelete: () => _delete(context, ref, m),
                                onMakeDefault: m.isDefault
                                    ? null
                                    : () => _makeDefault(context, ref, m),
                              ),
                          ],
                        ),
                ),
              ),
              const SizedBox(height: 12),
              PrimaryButton(
                label: 'Add Mobile Money account',
                onPressed: () => context.push('/account/payment-methods/add'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _MethodTile extends StatelessWidget {
  const _MethodTile({
    required this.method,
    required this.onDelete,
    this.onMakeDefault,
  });

  final SavedPaymentMethod method;
  final VoidCallback onDelete;
  final VoidCallback? onMakeDefault;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: context.soma.bgSofter,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
        ),
        child: Row(
          children: [
            Container(
              width: 40,
              height: 40,
              decoration: BoxDecoration(
                color: context.soma.primaryTint,
                borderRadius: BorderRadius.circular(11),
              ),
              child: Icon(Icons.phone_android,
                  color: context.soma.primary, size: 20),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Flexible(
                        child: Text(
                          method.provider.label,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: context.text.label,
                        ),
                      ),
                      if (method.isDefault) ...[
                        const SizedBox(width: 8),
                        Container(
                          padding: const EdgeInsets.symmetric(
                              horizontal: 8, vertical: 2),
                          decoration: BoxDecoration(
                            color: context.soma.primaryTint,
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: Text(
                            'Default',
                            style: context.text.caption
                                .copyWith(color: context.soma.primaryTextOnTint),
                          ),
                        ),
                      ],
                    ],
                  ),
                  const SizedBox(height: 2),
                  Text('${method.phone} · ${method.accountName}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.text.caption),
                ],
              ),
            ),
            PopupMenuButton<String>(
              icon: Icon(Icons.more_vert, color: context.soma.textSecondary),
              color: context.soma.surface,
              onSelected: (value) {
                if (value == 'default') onMakeDefault?.call();
                if (value == 'delete') onDelete();
              },
              itemBuilder: (context) => [
                if (onMakeDefault != null)
                  PopupMenuItem(
                    value: 'default',
                    child: Text('Make default', style: context.text.label),
                  ),
                PopupMenuItem(
                  value: 'delete',
                  child: Text('Remove',
                      style: context.text.label.copyWith(color: context.soma.danger)),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _EmptyState extends StatelessWidget {
  const _EmptyState();

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.account_balance_wallet_outlined,
              size: 44, color: context.soma.textMuted),
          const SizedBox(height: 12),
          Text('No payment methods yet', style: context.text.titleM),
          const SizedBox(height: 6),
          Text(
            'Add a Mobile Money account to pay for deliveries\n'
            'and receive rider earnings.',
            style: context.text.caption,
            textAlign: TextAlign.center,
          ),
        ],
      ),
    );
  }
}
