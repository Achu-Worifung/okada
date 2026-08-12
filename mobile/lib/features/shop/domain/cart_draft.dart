import 'entities.dart';

/// One line in the in-progress cart: an item and how many.
class CartLine {
  const CartLine({required this.item, required this.quantity});

  final StoreItem item;
  final int quantity;

  double get lineTotal => item.price * quantity;

  CartLine copyWith({int? quantity}) =>
      CartLine(item: item, quantity: quantity ?? this.quantity);

  factory CartLine.fromJson(Map<String, dynamic> json) => CartLine(
        item: StoreItem.fromJson(json['item'] as Map<String, dynamic>),
        quantity: json['quantity'] as int,
      );

  Map<String, dynamic> toJson() => {
        'item': item.toJson(),
        'quantity': quantity,
      };
}

/// The customer's in-progress cart. A cart holds items from a single store —
/// adding an item from a different store replaces it (the controller enforces
/// that), because an order maps to one store's one delivery.
///
/// Mirrors the accumulator shape of `BookingDraft`: immutable, with `copyWith`
/// and a `toItemsPayload()` that builds the order body.
class CartDraft {
  const CartDraft({this.storeId, this.storeName, this.lines = const []});

  final String? storeId;
  final String? storeName;
  final List<CartLine> lines;

  bool get isEmpty => lines.isEmpty;

  int get itemCount => lines.fold(0, (n, l) => n + l.quantity);

  double get subtotal => lines.fold(0.0, (s, l) => s + l.lineTotal);

  int quantityOf(String itemId) {
    for (final l in lines) {
      if (l.item.id == itemId) return l.quantity;
    }
    return 0;
  }

  CartDraft copyWith({
    String? storeId,
    String? storeName,
    List<CartLine>? lines,
  }) =>
      CartDraft(
        storeId: storeId ?? this.storeId,
        storeName: storeName ?? this.storeName,
        lines: lines ?? this.lines,
      );

  /// The `items` array for POST /orders and /orders/quote.
  List<Map<String, dynamic>> toItemsPayload() =>
      [for (final l in lines) {'item_id': l.item.id, 'quantity': l.quantity}];

  factory CartDraft.fromJson(Map<String, dynamic> json) => CartDraft(
        storeId: json['store_id'] as String?,
        storeName: json['store_name'] as String?,
        lines: [
          for (final l in (json['lines'] as List? ?? const []))
            CartLine.fromJson(l as Map<String, dynamic>),
        ],
      );

  Map<String, dynamic> toJson() => {
        'store_id': storeId,
        'store_name': storeName,
        'lines': [for (final l in lines) l.toJson()],
      };
}
