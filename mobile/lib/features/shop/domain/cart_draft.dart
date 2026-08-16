import 'entities.dart';

/// One line in the in-progress cart: an item, which option of it, and how many.
///
/// The variant is what makes a line rather than the item: two Large jollof and
/// one Family are two lines of the same item, priced differently and packed
/// separately, and collapsing them onto the item id would silently charge the
/// wrong money for one of them.
class CartLine {
  const CartLine({required this.item, required this.quantity, this.variant});

  final StoreItem item;

  /// Null for a flat item — most of the catalog.
  final ItemVariant? variant;
  final int quantity;

  /// What one of these costs. The variant's price when there is one: the
  /// item's own price is only a fallback the seller set, and for a Family
  /// portion it is wrong by a factor of three.
  double get unitPrice => variant?.price ?? item.price;

  double get lineTotal => unitPrice * quantity;

  /// What to call this line. "Jollof rice · Large".
  ///
  /// A stock counter has no label, so a flat item is named by itself — reading
  /// "Fridge · " on a receipt would look like a rendering fault.
  String get name => variant == null || variant!.label.isEmpty
      ? item.name
      : '${item.name} · ${variant!.label}';

  /// How many of this line the store could actually hand over, or null when
  /// nothing is being counted.
  int? get available => variant?.stock;

  /// Identity within a cart. For a flat item this is just the item id, which
  /// is what it always was — so a cart saved before options existed still
  /// reads back with its lines intact.
  ///
  /// A stock counter keeps that flat key rather than qualifying it. The item
  /// still has exactly one line, and the screens that address it by item id —
  /// the catalog stepper's plus and minus — go on working when a seller starts
  /// counting stock, which is not a change a customer should be able to feel.
  String get key => variant == null || variant!.isDefault
      ? item.id
      : '${item.id}/${variant!.id}';

  CartLine copyWith({int? quantity}) => CartLine(
        item: item,
        variant: variant,
        quantity: quantity ?? this.quantity,
      );

  factory CartLine.fromJson(Map<String, dynamic> json) => CartLine(
        item: StoreItem.fromJson(json['item'] as Map<String, dynamic>),
        variant: json['variant'] == null
            ? null
            : ItemVariant.fromJson(json['variant'] as Map<String, dynamic>),
        quantity: json['quantity'] as int,
      );

  Map<String, dynamic> toJson() => {
        'item': item.toJson(),
        if (variant != null) 'variant': variant!.toJson(),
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

  /// Every unit of [itemId] in the cart, across whichever options were chosen.
  /// The catalog row asks this — it shows one item, not one combination.
  int quantityOf(String itemId) {
    var total = 0;
    for (final l in lines) {
      if (l.item.id == itemId) total += l.quantity;
    }
    return total;
  }

  /// The quantity of one exact line, keyed as [CartLine.key].
  int quantityOfLine(String key) {
    for (final l in lines) {
      if (l.key == key) return l.quantity;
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
  ///
  /// `variant_id` is omitted rather than sent as null for a flat item: the
  /// backend refuses a variant on an item that has none, and an absent key is
  /// the request that says "this item, as it comes".
  List<Map<String, dynamic>> toItemsPayload() => [
        for (final l in lines)
          {
            'item_id': l.item.id,
            if (l.variant != null) 'variant_id': l.variant!.id,
            'quantity': l.quantity,
          },
      ];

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
