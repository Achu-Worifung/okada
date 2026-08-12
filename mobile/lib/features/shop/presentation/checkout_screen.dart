import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/utils/gh_phone.dart';
import '../../../shared/utils/money.dart';
import '../../../shared/widgets/app_text_field.dart';
import '../../../shared/widgets/error_banner.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/screen_header.dart';
import '../../../shared/widgets/state_view.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../booking/domain/entities.dart' show GeoPlace;
import '../../booking/presentation/recipient_quick_fill.dart';
import '../../payment_methods/domain/payment_method.dart';
import '../../payment_methods/presentation/payment_methods_controller.dart';
import '../domain/entities.dart';
import 'shop_controller.dart';

/// Screen: choose where the order goes, who receives it, and how it's paid,
/// then place it. Clones the confirm-and-pay flow's shape (quote → payment →
/// submit) — and now clones its *components* too, rather than reimplementing
/// the field, the pay option and the error banner a second time.
class CheckoutScreen extends ConsumerStatefulWidget {
  const CheckoutScreen({super.key});

  @override
  ConsumerState<CheckoutScreen> createState() => _CheckoutScreenState();
}

class _CheckoutScreenState extends ConsumerState<CheckoutScreen> {
  final _landmark = TextEditingController();
  final _name = TextEditingController();
  final _phone = TextEditingController();

  /// Where the order is going. Chosen, not assumed: either a resolved search
  /// result or an explicit "use my current location".
  GeoPlace? _place;
  bool _locating = true;

  OrderQuote? _quote;
  bool _quoting = false;

  /// Null while the quote is healthy; the reason it failed otherwise. Kept
  /// apart from [_error] (the submit failure) so a stale quote message can't
  /// masquerade as a payment failure.
  String? _quoteError;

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
    _phone.text = ghPhoneLocalDigits(user?.phone ?? '');
    _locateOnce();
  }

  @override
  void dispose() {
    _landmark.dispose();
    _name.dispose();
    _phone.dispose();
    super.dispose();
  }

  /// Seeds the address with the device's position, which is right most of the
  /// time. Failing is no longer fatal — the user can search instead.
  Future<void> _locateOnce() async {
    final loc = await ref.read(locationServiceProvider).currentLocation();
    if (!mounted) return;
    setState(() {
      _locating = false;
      if (loc != null) {
        _place = GeoPlace(
          address: 'Current location',
          lat: loc.latitude,
          lng: loc.longitude,
        );
      }
    });
    if (_place != null) _refreshQuote();
  }

  Future<void> _pickAddress() async {
    final chosen = await context.push<GeoPlace>('/shop/checkout/address');
    if (chosen == null || !mounted) return;
    setState(() {
      _place = chosen;
      _quote = null;
      _quoteError = null;
    });
    _refreshQuote();
  }

  Future<void> _refreshQuote() async {
    final place = _place;
    if (place == null) return;
    setState(() {
      _quoting = true;
      _quoteError = null;
    });
    try {
      final quote = await ref
          .read(cartControllerProvider.notifier)
          .quote(lat: place.lat, lng: place.lng);
      if (mounted) setState(() => _quote = quote);
    } catch (error) {
      if (mounted) setState(() => _quoteError = asApiException(error).message);
    } finally {
      if (mounted) setState(() => _quoting = false);
    }
  }

  bool get _detailsComplete =>
      _name.text.trim().isNotEmpty &&
      ghPhoneLocalDigits(_phone.text).length >= 9;

  /// The order may only be placed once the total is known.
  ///
  /// The old guard was `_location != null`, which left the button live after a
  /// failed quote: the label fell back to a bare "Place order" and the
  /// customer committed to a total they had never been shown. Paying an
  /// unknown amount is the worst version of a trust failure in a flow whose
  /// whole job is trust.
  bool get _canSubmit =>
      _place != null && _quote != null && !_quoting && _detailsComplete;

  Future<void> _submit() async {
    final place = _place;
    if (place == null || _quote == null) return;
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final order = await ref.read(cartControllerProvider.notifier).submit(
            dropoffAddress: _dropoffAddress(place),
            lat: place.lat,
            lng: place.lng,
            recipientName: _name.text.trim(),
            recipientPhone: ghPhoneToE164(_phone.text),
            paymentMethod: _method,
            paymentMethodId: _methodId,
          );
      if (!mounted) return;
      // Land order status on top of the shop, so back returns to the store
      // list rather than an empty cart. `placed=1` tells the status screen
      // this is an arrival, not a revisit.
      context.go('/shop');
      context.push('/shop/order/${order.id}?placed=1');
    } catch (error) {
      if (mounted) setState(() => _error = asApiException(error).message);
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  /// The address string the rider reads: the resolved place plus whatever the
  /// customer added to help them find the actual door.
  String _dropoffAddress(GeoPlace place) {
    final landmark = _landmark.text.trim();
    return landmark.isEmpty ? place.address : '${place.address} — $landmark';
  }

  void _selectCash() => setState(() {
        _method = 'cash';
        _methodId = null;
      });

  void _selectMomoCheckout() => setState(() {
        _method = 'paystack';
        _methodId = null;
      });

  void _selectSavedMomo(String id) => setState(() {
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
    final gutter = somaGutter(context);

    if (cart.isEmpty) {
      // Cart was cleared (e.g. after a successful order) — nothing to check
      // out, so this is an empty state with a way forward rather than one
      // sentence in the middle of a blank screen.
      return Scaffold(
        body: SafeArea(
          child: EmptyState(
            icon: Icons.shopping_bag_outlined,
            title: 'Your cart is empty',
            body: 'There is nothing to check out. Pick a store and add a few '
                'items first.',
            actionLabel: 'Browse stores',
            onAction: () => context.go('/shop'),
          ),
        ),
      );
    }

    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            const ScreenHeader(title: 'Checkout'),
            Expanded(
              child: ListView(
                padding: EdgeInsets.fromLTRB(gutter, 20, gutter, 16),
                keyboardDismissBehavior:
                    ScrollViewKeyboardDismissBehavior.onDrag,
                children: [
                  Text('Deliver to', style: context.text.labelBold),
                  const SizedBox(height: 10),
                  _AddressRow(
                    locating: _locating,
                    place: _place,
                    onTap: _pickAddress,
                  ),
                  const SizedBox(height: 10),
                  AppTextField(
                    controller: _landmark,
                    hintText: 'House, floor or landmark (optional)',
                  ),
                  const SizedBox(height: 22),
                  Text("Who's receiving it?", style: context.text.labelBold),
                  const SizedBox(height: 10),
                  RecipientQuickFill(
                    onFill: (name, phoneDigits) => setState(() {
                      _name.text = name;
                      _phone.text = phoneDigits;
                    }),
                  ),
                  const SizedBox(height: 10),
                  AppTextField(
                    controller: _name,
                    hintText: 'Recipient name',
                    onChanged: (_) => setState(() {}),
                  ),
                  const SizedBox(height: 10),
                  AppTextField(
                    controller: _phone,
                    hintText: '20 987 6543',
                    keyboardType: TextInputType.phone,
                    onChanged: (_) => setState(() {}),
                    prefix: Padding(
                      padding: const EdgeInsets.only(left: 16, right: 8),
                      child: Text(
                        '+233',
                        style: context.text.label
                            .copyWith(color: context.soma.textSecondary),
                      ),
                    ),
                  ),
                  const SizedBox(height: 22),
                  Text('Summary', style: context.text.labelBold),
                  const SizedBox(height: 10),
                  _Summary(
                    subtotal: cart.subtotal,
                    quote: _quote,
                    quoting: _quoting,
                    error: _quoteError,
                    hasAddress: _place != null,
                    onRetry: _refreshQuote,
                  ),
                  const SizedBox(height: 22),
                  Text('Payment', style: context.text.labelBold),
                  const SizedBox(height: 10),
                  _PayOption(
                    icon: Icons.payments_outlined,
                    label: 'Cash on delivery',
                    sublabel: 'Pay the rider when your order arrives',
                    selected: _method == 'cash',
                    onTap: _selectCash,
                  ),
                  for (final m in saved)
                    _PayOption(
                      icon: Icons.smartphone_outlined,
                      label: m.provider.label,
                      sublabel: m.phone,
                      selected: _method == 'paystack' && _methodId == m.id,
                      onTap: () => _selectSavedMomo(m.id),
                    ),
                  _PayOption(
                    icon: Icons.credit_card,
                    // Paystack is our processor, not a thing the customer has
                    // heard of. They know MoMo and they know cards.
                    label: 'Mobile Money or card',
                    sublabel: 'Pay now in a secure checkout',
                    selected: _method == 'paystack' && _methodId == null,
                    onTap: _selectMomoCheckout,
                  ),
                ],
              ),
            ),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, 0, gutter, 16),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (_error != null) ...[
                    ErrorBanner(
                      message: _error!,
                      fallback: "We couldn't place the order. Check your "
                          'connection and try again.',
                    ),
                    const SizedBox(height: 12),
                  ],
                  if (_error == null && !_canSubmit && !_locating) ...[
                    Text(
                      _blockedReason,
                      textAlign: TextAlign.center,
                      style: context.text.caption,
                    ),
                    const SizedBox(height: 10),
                  ],
                  PrimaryButton(
                    label: _quote == null
                        ? 'Place order'
                        : 'Place order · ${money(_quote!.total)}',
                    busy: _submitting,
                    onPressed: _canSubmit ? _submit : null,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  /// Says which of the preconditions is missing, rather than leaving an inert
  /// button and no explanation.
  String get _blockedReason {
    if (_place == null) return 'Choose where the order should be delivered.';
    if (_quoting) return 'Working out the delivery fee…';
    if (_quote == null) return "We couldn't price the delivery yet.";
    return "Add the recipient's name and phone number.";
  }
}

/// The chosen delivery address, as a tappable row rather than a status line.
///
/// The old version was a read-only strip reporting whether GPS had worked. It
/// could tell you location was unavailable but gave you nothing to do about it
/// except retry the same lookup.
class _AddressRow extends StatelessWidget {
  const _AddressRow({
    required this.locating,
    required this.place,
    required this.onTap,
  });

  final bool locating;
  final GeoPlace? place;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final soma = context.soma;
    final chosen = place != null;
    final title = locating
        ? 'Finding your location…'
        : (place?.address ?? 'Choose a delivery address');
    final subtitle = locating
        ? 'One moment'
        : (chosen
            ? 'Tap to change'
            : 'Search an address, or use where you are');

    return Semantics(
      button: true,
      label: 'Delivery address: $title. Tap to change.',
      excludeSemantics: true,
      child: InkWell(
        borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        onTap: locating ? null : onTap,
        child: Container(
          constraints:
              const BoxConstraints(minHeight: SomaSpacing.minTapTarget),
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: soma.surface,
            borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
            border: Border.all(
              color: chosen ? soma.border : soma.danger,
              width: 1.5,
            ),
          ),
          child: Row(
            children: [
              Icon(
                chosen
                    ? Icons.location_on_outlined
                    : Icons.location_off_outlined,
                size: 20,
                color: chosen ? soma.primary : soma.danger,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.text.label,
                    ),
                    const SizedBox(height: 2),
                    Text(subtitle, style: context.text.caption),
                  ],
                ),
              ),
              Icon(Icons.chevron_right, color: soma.textMuted),
            ],
          ),
        ),
      ),
    );
  }
}

/// Items, delivery, total — in a panel, matching the identical table on the
/// order status screen, which had one while this didn't.
class _Summary extends StatelessWidget {
  const _Summary({
    required this.subtotal,
    required this.quote,
    required this.quoting,
    required this.error,
    required this.hasAddress,
    required this.onRetry,
  });

  final double subtotal;
  final OrderQuote? quote;
  final bool quoting;
  final String? error;
  final bool hasAddress;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    Widget line(String label, Widget value, {bool bold = false}) => Padding(
          padding: const EdgeInsets.symmetric(vertical: 6),
          child: Row(
            children: [
              Expanded(
                child: Text(
                  label,
                  style: bold
                      ? context.text.titleM
                      : context.text.label
                          .copyWith(color: context.soma.textSecondary),
                ),
              ),
              value,
            ],
          ),
        );

    Widget amount(String text, {bool bold = false}) => Text(
          text,
          style: bold ? context.text.titleM : context.text.label,
        );

    final Widget deliveryValue;
    if (quote != null) {
      deliveryValue = amount(money(quote!.deliveryFare));
    } else if (quoting) {
      deliveryValue = SizedBox(
        width: 14,
        height: 14,
        child: CircularProgressIndicator(
          strokeWidth: 2,
          color: context.soma.textMuted,
        ),
      );
    } else if (!hasAddress) {
      deliveryValue = Text('Pick an address', style: context.text.caption);
    } else {
      deliveryValue = Text('Unavailable', style: context.text.caption);
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      decoration: BoxDecoration(
        color: context.soma.bgSofter,
        borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      ),
      child: Column(
        children: [
          line('Items', amount(money(subtotal))),
          line('Delivery', deliveryValue),
          Divider(height: 18, color: context.soma.border),
          line(
            'Total',
            amount(quote == null ? '—' : money(quote!.total), bold: true),
            bold: true,
          ),
          if (error != null) ...[
            Divider(height: 18, color: context.soma.border),
            Row(
              children: [
                Expanded(
                  child: Text(
                    error!,
                    style: context.text.caption
                        .copyWith(color: context.soma.danger),
                  ),
                ),
                TextButton(
                  onPressed: onRetry,
                  style: TextButton.styleFrom(
                    minimumSize: const Size(64, 48),
                    foregroundColor: context.soma.primary,
                  ),
                  child: Text(
                    'Retry',
                    style: context.text.labelBold
                        .copyWith(color: context.soma.primary),
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _PayOption extends StatelessWidget {
  const _PayOption({
    required this.icon,
    required this.label,
    required this.sublabel,
    required this.selected,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final String sublabel;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final soma = context.soma;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Semantics(
        inMutuallyExclusiveGroup: true,
        selected: selected,
        button: true,
        label: '$label. $sublabel',
        excludeSemantics: true,
        child: InkWell(
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
          onTap: onTap,
          child: Container(
            constraints:
                const BoxConstraints(minHeight: SomaSpacing.minTapTarget),
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
            decoration: BoxDecoration(
              color: selected ? soma.primaryTint : soma.surface,
              borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
              border: Border.all(
                color: selected ? soma.primary : soma.border,
                width: 1.5,
              ),
            ),
            child: Row(
              children: [
                Icon(
                  icon,
                  size: 22,
                  color: selected ? soma.primary : soma.textSecondary,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        label,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: context.text.label,
                      ),
                      const SizedBox(height: 1),
                      Text(
                        sublabel,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        // On the tint, text takes a darker shade of the tint's
                        // own hue — never a neutral grey laid over colour.
                        style: context.text.caption.copyWith(
                          color: selected ? soma.primaryTextOnTint : null,
                        ),
                      ),
                    ],
                  ),
                ),
                Icon(
                  selected
                      ? Icons.radio_button_checked
                      : Icons.radio_button_unchecked,
                  color: selected ? soma.primary : soma.textMuted,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
