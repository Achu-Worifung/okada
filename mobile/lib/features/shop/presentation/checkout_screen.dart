import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../booking/presentation/confirm_pay_screen.dart' show money;
import '../../payment_methods/domain/payment_method.dart';
import '../../payment_methods/presentation/payment_methods_controller.dart';
import '../domain/entities.dart';
import 'shop_controller.dart';

/// Screen: enter the delivery address, pick a payment method, and place the
/// order. Clones the confirm-and-pay flow's shape (quote → payment → submit).
class CheckoutScreen extends ConsumerStatefulWidget {
  const CheckoutScreen({super.key});

  @override
  ConsumerState<CheckoutScreen> createState() => _CheckoutScreenState();
}

class _CheckoutScreenState extends ConsumerState<CheckoutScreen> {
  final _address = TextEditingController();
  final _name = TextEditingController();
  final _phone = TextEditingController();

  LatLng? _location;
  bool _locating = true;
  OrderQuote? _quote;
  bool _quoting = false;

  // 'cash' or 'paystack'; _methodId is set only for a saved MoMo account.
  String _method = 'cash';
  String? _methodId;

  bool _submitting = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final user = ref.read(authControllerProvider).user;
    _name.text = user?.name ?? '';
    _phone.text = user?.phone ?? '';
    _locate();
  }

  @override
  void dispose() {
    _address.dispose();
    _name.dispose();
    _phone.dispose();
    super.dispose();
  }

  Future<void> _locate() async {
    setState(() => _locating = true);
    final loc = await ref.read(locationServiceProvider).currentLocation();
    if (!mounted) return;
    setState(() {
      _location = loc;
      _locating = false;
    });
    if (loc != null) _refreshQuote();
  }

  Future<void> _refreshQuote() async {
    final loc = _location;
    if (loc == null) return;
    setState(() => _quoting = true);
    try {
      final quote = await ref
          .read(cartControllerProvider.notifier)
          .quote(lat: loc.latitude, lng: loc.longitude);
      if (mounted) setState(() => _quote = quote);
    } catch (error) {
      if (mounted) setState(() => _error = asApiException(error).message);
    } finally {
      if (mounted) setState(() => _quoting = false);
    }
  }

  Future<void> _submit() async {
    final loc = _location;
    if (loc == null) {
      setState(() => _error = 'We need your location to deliver the order.');
      return;
    }
    if (_address.text.trim().isEmpty ||
        _name.text.trim().isEmpty ||
        _phone.text.trim().isEmpty) {
      setState(() => _error = 'Add your address, name and phone number.');
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final order = await ref.read(cartControllerProvider.notifier).submit(
            dropoffAddress: _address.text.trim(),
            lat: loc.latitude,
            lng: loc.longitude,
            recipientName: _name.text.trim(),
            recipientPhone: _phone.text.trim(),
            paymentMethod: _method,
            paymentMethodId: _methodId,
          );
      if (!mounted) return;
      // Land order status on top of the shop, so back returns to the store list
      // rather than an empty cart.
      context.go('/shop');
      context.push('/shop/order/${order.id}');
    } catch (error) {
      if (mounted) setState(() => _error = asApiException(error).message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  void _selectCash() => setState(() {
        _method = 'cash';
        _methodId = null;
      });

  void _selectPaystack() => setState(() {
        _method = 'paystack';
        _methodId = null;
      });

  void _selectMomo(String id) => setState(() {
        _method = 'paystack';
        _methodId = id;
      });

  @override
  Widget build(BuildContext context) {
    final cart = ref.watch(cartControllerProvider);
    final saved = ref.watch(paymentMethodsProvider).maybeWhen(
          data: (list) => list,
          orElse: () => const <SavedPaymentMethod>[],
        );

    if (cart.isEmpty) {
      // Cart was cleared (e.g. after a successful order) — nothing to check out.
      return Scaffold(
        body: SafeArea(
          child: Center(
            child: Text('Your cart is empty.', style: context.text.body),
          ),
        ),
      );
    }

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
                  Text('Checkout', style: context.text.h3),
                ],
              ),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(22, 20, 22, 16),
                children: [
                  Text('Deliver to', style: context.text.labelBold),
                  const SizedBox(height: 12),
                  _LocationRow(
                    locating: _locating,
                    hasLocation: _location != null,
                    onRetry: _locate,
                  ),
                  const SizedBox(height: 12),
                  _TextField(
                    controller: _address,
                    label: 'Delivery address',
                    hint: 'House / landmark to help the rider find you',
                  ),
                  const SizedBox(height: 12),
                  _TextField(controller: _name, label: 'Recipient name'),
                  const SizedBox(height: 12),
                  _TextField(
                    controller: _phone,
                    label: 'Recipient phone',
                    keyboardType: TextInputType.phone,
                  ),
                  const SizedBox(height: 22),
                  Text('Summary', style: context.text.labelBold),
                  const SizedBox(height: 12),
                  _Summary(
                    subtotal: cart.subtotal,
                    quote: _quote,
                    quoting: _quoting,
                  ),
                  const SizedBox(height: 22),
                  Text('Payment', style: context.text.labelBold),
                  const SizedBox(height: 12),
                  _PayOption(
                    icon: Icons.payments_outlined,
                    label: 'Cash on delivery',
                    selected: _method == 'cash',
                    onTap: _selectCash,
                  ),
                  for (final m in saved)
                    _PayOption(
                      icon: Icons.phone_android,
                      label: '${m.provider.label} · ${m.phone}',
                      selected: _method == 'paystack' && _methodId == m.id,
                      onTap: () => _selectMomo(m.id),
                    ),
                  _PayOption(
                    icon: Icons.credit_card,
                    label: 'Card / Mobile Money (Paystack)',
                    selected: _method == 'paystack' && _methodId == null,
                    onTap: _selectPaystack,
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 0, 22, 16),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (_error != null) ...[
                    _ErrorBanner(message: _error!),
                    const SizedBox(height: 12),
                  ],
                  PrimaryButton(
                    label: _quote == null
                        ? 'Place order'
                        : 'Place order · ${money(_quote!.total)}',
                    busy: _submitting,
                    onPressed: _location != null ? _submit : null,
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

class _LocationRow extends StatelessWidget {
  const _LocationRow({
    required this.locating,
    required this.hasLocation,
    required this.onRetry,
  });

  final bool locating;
  final bool hasLocation;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      ),
      child: Row(
        children: [
          Icon(
            hasLocation ? Icons.my_location : Icons.location_disabled,
            size: 20,
            color: hasLocation ? context.soma.primary : context.soma.danger,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              locating
                  ? 'Finding your location…'
                  : hasLocation
                      ? 'Using your current location for delivery.'
                      : 'Location unavailable — enable it to order.',
              style: context.text.caption,
            ),
          ),
          if (!locating && !hasLocation)
            TextButton(
              onPressed: onRetry,
              child: Text('Retry',
                  style: context.text.labelBold
                      .copyWith(color: context.soma.primary)),
            ),
        ],
      ),
    );
  }
}

class _Summary extends StatelessWidget {
  const _Summary({
    required this.subtotal,
    required this.quote,
    required this.quoting,
  });

  final double subtotal;
  final OrderQuote? quote;
  final bool quoting;

  @override
  Widget build(BuildContext context) {
    Widget line(String label, String value, {bool bold = false}) => Padding(
          padding: const EdgeInsets.symmetric(vertical: 6),
          child: Row(
            children: [
              Expanded(
                child: Text(label,
                    style: bold
                        ? context.text.titleM
                        : context.text.label
                            .copyWith(color: context.soma.textSecondary)),
              ),
              Text(value, style: bold ? context.text.titleM : context.text.label),
            ],
          ),
        );
    return Column(
      children: [
        line('Items', money(subtotal)),
        line(
          'Delivery',
          quote == null ? (quoting ? '…' : '—') : money(quote!.deliveryFare),
        ),
        Divider(height: 18, color: context.soma.border),
        line('Total', money(quote?.total ?? subtotal), bold: true),
      ],
    );
  }
}

class _PayOption extends StatelessWidget {
  const _PayOption({
    required this.icon,
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final IconData icon;
  final String label;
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
              Icon(icon,
                  color: selected
                      ? context.soma.primary
                      : context.soma.textSecondary,
                  size: 22),
              const SizedBox(width: 12),
              Expanded(
                child: Text(label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.label),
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

class _TextField extends StatelessWidget {
  const _TextField({
    required this.controller,
    required this.label,
    this.hint,
    this.keyboardType,
  });

  final TextEditingController controller;
  final String label;
  final String? hint;
  final TextInputType? keyboardType;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: context.text.caption),
        const SizedBox(height: 6),
        TextField(
          controller: controller,
          keyboardType: keyboardType,
          style: context.text.label,
          decoration: InputDecoration(
            hintText: hint,
            filled: true,
            fillColor: context.soma.surfaceRaised,
            contentPadding:
                const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
              borderSide: BorderSide(color: context.soma.border, width: 1.5),
            ),
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
              borderSide: BorderSide(color: context.soma.border, width: 1.5),
            ),
            focusedBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
              borderSide: BorderSide(color: context.soma.primary, width: 1.5),
            ),
          ),
        ),
      ],
    );
  }
}

class _ErrorBanner extends StatelessWidget {
  const _ErrorBanner({required this.message});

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
            child: Text(message, style: context.text.caption.copyWith(color: danger)),
          ),
        ],
      ),
    );
  }
}
