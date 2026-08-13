import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
import '../data/shop_api.dart';
import '../domain/cart_draft.dart';
import '../domain/entities.dart';

/// DI wiring for the shop feature.
final shopApiProvider = Provider<ShopApi>((ref) => ShopApi(ref.read(dioProvider)));

/// Open, deliverable stores for the shop screen.
final storesProvider = FutureProvider.autoDispose<List<Store>>(
  (ref) => ref.read(shopApiProvider).listStores(),
);

/// A single store with its available catalog.
final storeDetailProvider =
    FutureProvider.autoDispose.family<StoreDetail, String>(
  (ref, id) => ref.read(shopApiProvider).getStore(id),
);

/// The customer's own orders, newest first.
final shopOrdersProvider = FutureProvider.autoDispose<List<ShopOrder>>(
  (ref) => ref.read(shopApiProvider).listOrders(),
);

/// A single order, kept fresh while it is still moving.
///
/// The order screen used to change only when the user pulled it down, which
/// left the app's most anxious screen — money spent, food cooking, a stranger
/// on the way — showing a state that could be half an hour stale. Marketplace
/// orders have no socket of their own until a rider picks one up and the
/// delivery channel takes over, so this polls in the gap.
///
/// 45 seconds is chosen against the data cost, not against the animation: the
/// payload is one small JSON object, seller-side transitions happen on the
/// scale of minutes, and a tighter loop would spend the user's bundle to show
/// them the same word. Polling stops the moment the order is terminal, and
/// autoDispose stops it when the screen goes away.
final shopOrderProvider = FutureProvider.autoDispose.family<ShopOrder, String>(
  (ref, id) async {
    final order = await ref.read(shopApiProvider).getOrder(id);
    if (!order.status.isTerminal) {
      final timer = Timer(
        const Duration(seconds: 45),
        () => ref.invalidateSelf(),
      );
      ref.onDispose(timer.cancel);
    }
    return order;
  },
);

/// Published reviews for a store.
final storeReviewsProvider =
    FutureProvider.autoDispose.family<List<Review>, String>(
  (ref, storeId) => ref.read(shopApiProvider).listReviews(storeId),
);

final cartControllerProvider =
    NotifierProvider<CartController, CartDraft>(CartController.new);

/// Holds the in-progress cart and exposes intent methods for the shop flow.
class CartController extends Notifier<CartDraft> {
  ShopApi get _api => ref.read(shopApiProvider);

  @override
  CartDraft build() {
    // Riverpod builds synchronously, so the restored cart arrives a frame or
    // two later. That is fine — an empty cart briefly showing as empty is the
    // truth until the read completes — but it does mean nothing may assume
    // state is final in the first frame.
    _restore();
    return const CartDraft();
  }

  Future<void> _restore() async {
    final saved = await ref.read(cartStorageProvider).load();
    // Only adopt the saved cart if nothing has been added in the meantime;
    // a user who was faster than the disk keeps what they just tapped.
    if (state.isEmpty && !saved.isEmpty) state = saved;
  }

  void _commit(CartDraft draft) {
    state = draft;
    // Fire and forget: the tap has already been reflected in state, and a
    // failed write costs a restored cart, not a broken interaction.
    unawaited(ref.read(cartStorageProvider).save(draft));
  }

  void reset() => _commit(const CartDraft());

  /// Whether adding from [storeId] would discard what's already in the cart.
  ///
  /// An order maps to one store's one delivery, so a cart can only hold one
  /// store — but that is the app's constraint, not something the user agreed
  /// to. Callers ask this first and get consent before calling [add]; the
  /// controller no longer quietly throws work away.
  bool wouldReplaceCart(String storeId) =>
      !state.isEmpty && state.storeId != storeId;

  /// Add one of [item] from [store], replacing a different store's cart.
  void add(StoreItem item, Store store) {
    final sameStore = state.storeId == store.id;
    final lines = sameStore ? [...state.lines] : <CartLine>[];
    final index = lines.indexWhere((l) => l.item.id == item.id);
    if (index == -1) {
      lines.add(CartLine(item: item, quantity: 1));
    } else {
      lines[index] = lines[index].copyWith(quantity: lines[index].quantity + 1);
    }
    _commit(
      CartDraft(storeId: store.id, storeName: store.name, lines: lines),
    );
  }

  /// Bump an item already in the cart by one (used by the cart's own stepper,
  /// where the full [Store] isn't in hand — only the existing line).
  void increment(String itemId) {
    final lines = [
      for (final l in state.lines)
        if (l.item.id == itemId) l.copyWith(quantity: l.quantity + 1) else l,
    ];
    _commit(state.copyWith(lines: lines));
  }

  /// One fewer, and gone at zero. There is no separate `remove` — there was
  /// one, and nothing ever called it, because the stepper's minus button is
  /// the only way a line leaves the cart. At a quantity of one it renders as a
  /// delete glyph and says so, which is what makes the single path honest
  /// rather than hidden.
  void decrement(String itemId) {
    final lines = <CartLine>[];
    for (final l in state.lines) {
      if (l.item.id == itemId) {
        if (l.quantity > 1) lines.add(l.copyWith(quantity: l.quantity - 1));
      } else {
        lines.add(l);
      }
    }
    _commit(lines.isEmpty ? const CartDraft() : state.copyWith(lines: lines));
  }

  /// Server-side price preview for the current cart delivered to [lat],[lng].
  Future<OrderQuote> quote({required double lat, required double lng}) {
    return _api.quote({
      'store_id': state.storeId,
      'items': state.toItemsPayload(),
      'dropoff_lat': lat,
      'dropoff_lng': lng,
    });
  }

  /// Place the order, charging goods + delivery. Clears the cart on success.
  Future<ShopOrder> submit({
    required String dropoffAddress,
    required double lat,
    required double lng,
    required String recipientName,
    required String recipientPhone,
    String? note,
    required String paymentMethod,
    String? paymentMethodId,
  }) async {
    final order = await _api.placeOrder({
      'store_id': state.storeId,
      'items': state.toItemsPayload(),
      'dropoff_address': dropoffAddress,
      'dropoff_lat': lat,
      'dropoff_lng': lng,
      'recipient_name': recipientName,
      'recipient_phone': recipientPhone,
      if (note != null && note.isNotEmpty) 'note': note,
      'payment_method': paymentMethod,
      if (paymentMethodId != null) 'payment_method_id': paymentMethodId,
    });
    reset();
    return order;
  }
}
