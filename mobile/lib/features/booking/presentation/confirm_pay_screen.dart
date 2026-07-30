import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../payment_methods/domain/payment_method.dart';
import '../../payment_methods/presentation/payment_methods_controller.dart';
import '../domain/booking_draft.dart';
import '../domain/entities.dart';
import 'booking_controller.dart';
import '../../../core/theme/palette.dart';

String money(double amount) => 'GH₵ ${amount.toStringAsFixed(2)}';

/// Screen 08 — review the route, fare breakdown and pay.
class ConfirmPayScreen extends ConsumerStatefulWidget {
  const ConfirmPayScreen({super.key});

  @override
  ConsumerState<ConfirmPayScreen> createState() => _ConfirmPayScreenState();
}

class _ConfirmPayScreenState extends ConsumerState<ConfirmPayScreen> {
  late final Future<Fare> _quote;
  bool _submitting = false;
  bool _preselectedMethod = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _quote = ref.read(bookingControllerProvider.notifier).refreshQuote();
  }

  Future<void> _confirm() async {
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      // The order endpoint handles both a single delivery and a multi-drop
      // order that the backend may split across riders.
      final order =
          await ref.read(bookingControllerProvider.notifier).submitOrder();
      if (!mounted) return;
      if (order.split) {
        // Divergent drops became several deliveries; each appears in Activity.
        // Land on the first and tell the sender the order was split.
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              'Your order was split across ${order.deliveries.length} riders — '
              'track each in Activity.',
            ),
          ),
        );
      }
      // Land tracking on top of Activity: back (or the close button) returns
      // to the order list instead of leaving the sender stuck on tracking.
      context.go('/activity');
      context.push('/track/${order.deliveries.first.id}');
    } catch (error) {
      // A payment/booking failure is high-stakes — surface it persistently with
      // a retry, not a snackbar the user can miss.
      if (mounted) setState(() => _error = asApiException(error).message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  /// Saved MoMo accounts as pay options, then the hosted checkout, then a
  /// link to add an account. The user's default account is preselected once.
  Widget _paymentSection(BookingDraft draft) {
    final methods = ref.watch(paymentMethodsProvider);
    final saved = methods.maybeWhen(
      data: (list) => list,
      orElse: () => const <SavedPaymentMethod>[],
    );

    if (!_preselectedMethod && methods.hasValue) {
      _preselectedMethod = true;
      if (saved.isNotEmpty && draft.paymentMethodId == null) {
        final defaultId = saved.first.id; // default sorts first
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) {
            ref
                .read(bookingControllerProvider.notifier)
                .setPaymentMethodId(defaultId);
          }
        });
      }
    }

    final notifier = ref.read(bookingControllerProvider.notifier);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final m in saved)
          _MomoOption(
            method: m,
            selected: draft.paymentMethodId == m.id,
            onTap: () => notifier.setPaymentMethodId(m.id),
          ),
        _PaymentOption(
          method: PaymentMethod.paystack,
          selected: draft.paymentMethodId == null,
          onTap: () => notifier.setPaymentMethodId(null),
        ),
        TextButton(
          style: TextButton.styleFrom(padding: EdgeInsets.zero),
          onPressed: () => context.push('/account/payment-methods/add'),
          child: Text(
            'Add Mobile Money account',
            style: context.text.labelBold.copyWith(color: context.soma.primary),
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final draft = ref.watch(bookingControllerProvider);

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
                  Text('Confirm and pay', style: context.text.h3),
                ],
              ),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(22, 20, 22, 16),
                children: [
                  _RouteSummary(
                    pickup: draft.pickup?.address ?? '',
                    dropoff: draft.dropoff?.address ?? '',
                  ),
                  const SizedBox(height: 22),
                  Text('Fare', style: context.text.labelBold),
                  const SizedBox(height: 12),
                  FutureBuilder<Fare>(
                    future: _quote,
                    builder: (context, snapshot) {
                      if (snapshot.connectionState != ConnectionState.done) {
                        return Padding(
                          padding: EdgeInsets.all(16),
                          child: Center(
                            child: CircularProgressIndicator(
                              color: context.soma.primary,
                            ),
                          ),
                        );
                      }
                      if (snapshot.hasError) {
                        return Text(
                          asApiException(snapshot.error!).message,
                          style: context.text.body,
                        );
                      }
                      return _FareBreakdown(fare: snapshot.data!);
                    },
                  ),
                  if (draft.isMultiDrop) ...[
                    const SizedBox(height: 10),
                    Text(
                      'Shown for the first drop-off. With '
                      '${draft.additionalDrops.length} more stop(s), the final '
                      'total is confirmed when you book.',
                      style: context.text.caption,
                    ),
                  ],
                  const SizedBox(height: 22),
                  Text('Payment', style: context.text.labelBold),
                  const SizedBox(height: 12),
                  // Cash was retired — everything settles through Paystack:
                  // either a saved MoMo account debited directly, or the
                  // hosted checkout. A failure loading saved methods must
                  // never block payment, so it degrades to checkout-only.
                  _paymentSection(draft),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 0, 22, 16),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (_error != null) ...[
                    _PayError(message: _error!),
                    const SizedBox(height: 12),
                  ],
                  PrimaryButton(
                    label: _error == null ? 'Confirm and pay' : 'Try again',
                    busy: _submitting,
                    onPressed: draft.hasPackageDetails ? _confirm : null,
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

/// A persistent, empathetic failure banner for the pay step — names the problem
/// and leaves the primary button as a labelled retry.
class _PayError extends StatelessWidget {
  const _PayError({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) {
    final danger = context.soma.danger;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: context.soma.dangerTint,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.error_outline_rounded, color: danger, size: 20),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              message.isEmpty
                  ? "We couldn't take the payment. Check your connection and "
                      'try again.'
                  : message,
              style: context.text.caption.copyWith(color: danger),
            ),
          ),
        ],
      ),
    );
  }
}

class _RouteSummary extends StatelessWidget {
  const _RouteSummary({required this.pickup, required this.dropoff});

  final String pickup;
  final String dropoff;

  @override
  Widget build(BuildContext context) {
    Widget row(Color color, bool square, String label, String value) => Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Container(
            width: 11,
            height: 11,
            decoration: BoxDecoration(
              color: color,
              shape: square ? BoxShape.rectangle : BoxShape.circle,
              borderRadius: square ? BorderRadius.circular(2) : null,
            ),
          ),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: context.text.caption),
              Text(value, style: context.text.label),
            ],
          ),
        ),
      ],
    );

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      ),
      child: Column(
        children: [
          row(context.soma.primary, false, 'Pickup', pickup),
          Padding(
            padding: EdgeInsets.symmetric(vertical: 10),
            child: Divider(height: 1, color: context.soma.border),
          ),
          row(context.soma.ink, true, 'Drop-off', dropoff),
        ],
      ),
    );
  }
}

class _FareBreakdown extends StatelessWidget {
  const _FareBreakdown({required this.fare});

  final Fare fare;

  @override
  Widget build(BuildContext context) {
    Widget line(String label, String value, {bool bold = false}) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          Expanded(
            child: Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: bold
                  ? context.text.titleM
                  : context.text.label.copyWith(color: context.soma.textSecondary),
            ),
          ),
          const SizedBox(width: 12),
          Text(value, style: bold ? context.text.titleM : context.text.label),
        ],
      ),
    );

    return Column(
      children: [
        line('Base fare', money(fare.baseFare)),
        line(
          'Distance (${fare.distanceKm.toStringAsFixed(1)} km)',
          money(fare.distanceFee),
        ),
        line('Service fee', money(fare.serviceFee)),
        Divider(height: 18, color: context.soma.border),
        line('Total', money(fare.totalFare), bold: true),
      ],
    );
  }
}

/// A saved Mobile Money account as a selectable pay option.
class _MomoOption extends StatelessWidget {
  const _MomoOption({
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
      padding: const EdgeInsets.only(bottom: 10),
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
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
                size: 22,
              ),
              const SizedBox(width: 12),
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

class _PaymentOption extends StatelessWidget {
  const _PaymentOption({
    required this.method,
    required this.selected,
    required this.onTap,
  });

  final PaymentMethod method;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final icon = method == PaymentMethod.cash
        ? Icons.payments_outlined
        : Icons.credit_card;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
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
                icon,
                color: selected ? context.soma.primary : context.soma.textSecondary,
                size: 22,
              ),
              const SizedBox(width: 12),
              Expanded(child: Text(method.label, style: context.text.label)),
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
