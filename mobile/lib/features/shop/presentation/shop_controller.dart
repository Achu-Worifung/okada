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

/// A single order, refetched (used by the order status screen).
final shopOrderProvider = FutureProvider.autoDispose.family<ShopOrder, String>(
  (ref, id) => ref.read(shopApiProvider).getOrder(id),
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
  CartDraft build() => const CartDraft();

  void reset() => state = const CartDraft();

  /// Add one of [item] from [store]. A cart holds a single store's items, so
  /// adding from a different store starts a fresh cart.
  void add(StoreItem item, Store store) {
    final sameStore = state.storeId == store.id;
    final lines = sameStore ? [...state.lines] : <CartLine>[];
    final index = lines.indexWhere((l) => l.item.id == item.id);
    if (index == -1) {
      lines.add(CartLine(item: item, quantity: 1));
    } else {
      lines[index] = lines[index].copyWith(quantity: lines[index].quantity + 1);
    }
    state = CartDraft(storeId: store.id, storeName: store.name, lines: lines);
  }

  /// Bump an item already in the cart by one (used by the cart's own stepper,
  /// where the full [Store] isn't in hand — only the existing line).
  void increment(String itemId) {
    final lines = [
      for (final l in state.lines)
        if (l.item.id == itemId) l.copyWith(quantity: l.quantity + 1) else l,
    ];
    state = state.copyWith(lines: lines);
  }

  void decrement(String itemId) {
    final lines = <CartLine>[];
    for (final l in state.lines) {
      if (l.item.id == itemId) {
        if (l.quantity > 1) lines.add(l.copyWith(quantity: l.quantity - 1));
      } else {
        lines.add(l);
      }
    }
    state = lines.isEmpty ? const CartDraft() : state.copyWith(lines: lines);
  }

  void remove(String itemId) {
    final lines = state.lines.where((l) => l.item.id != itemId).toList();
    state = lines.isEmpty ? const CartDraft() : state.copyWith(lines: lines);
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
