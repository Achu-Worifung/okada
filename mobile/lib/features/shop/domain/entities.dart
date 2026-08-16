/// Domain models for the shop (marketplace) feature.
///
/// Mirrors the backend's stores + orders response models. Wire values (enum
/// names / string fields) match `app/modules/stores` and `app/modules/orders`.
library;

import '../../../core/config/app_config.dart';

/// A store a customer can browse and order from.
class Store {
  const Store({
    required this.id,
    required this.name,
    required this.description,
    required this.logoPath,
    required this.bannerPath,
    required this.category,
    required this.address,
    required this.lat,
    required this.lng,
    required this.isOpen,
    required this.isDeliverable,
    this.ratingAvg = 0,
    this.ratingCount = 0,
  });

  final String id;
  final String name;
  final String? description;
  final String? logoPath;
  final String? bannerPath;
  final String? category;
  final String? address;
  final double? lat;
  final double? lng;
  /// Whether the store is taking orders *right now*. A seller can leave their
  /// store open and let weekly opening hours decide the rest, so this is the
  /// backend's `is_open_now` — the switch narrowed by those hours — not the
  /// switch itself.
  final bool isOpen;
  final bool isDeliverable;
  final double ratingAvg;
  final int ratingCount;

  /// Public URL for the store's logo, or null when it has none. The bytes are
  /// served (tokenless) by the backend's `GET /stores/{id}/logo` route.
  String? get logoUrl =>
      logoPath == null ? null : '${AppConfig.apiBaseUrl}/stores/$id/logo';

  /// Public URL for the store's wide banner, or null when it has none.
  String? get bannerUrl =>
      bannerPath == null ? null : '${AppConfig.apiBaseUrl}/stores/$id/banner';

  factory Store.fromJson(Map<String, dynamic> json) => Store(
        id: json['id'] as String,
        name: json['name'] as String,
        description: json['description'] as String?,
        logoPath: json['logo_path'] as String?,
        bannerPath: json['banner_path'] as String?,
        category: json['category'] as String?,
        address: json['address'] as String?,
        lat: (json['lat'] as num?)?.toDouble(),
        lng: (json['lng'] as num?)?.toDouble(),
        // Falls back to `is_open` so a client running against an older backend
        // (one without opening hours) still reads the field it does send.
        isOpen: json['is_open_now'] as bool? ?? json['is_open'] as bool? ?? false,
        isDeliverable: json['is_deliverable'] as bool? ?? false,
        ratingAvg: (json['rating_avg'] as num?)?.toDouble() ?? 0,
        ratingCount: json['rating_count'] as int? ?? 0,
      );
}

/// One published review of a store.
class Review {
  const Review({
    required this.id,
    required this.rating,
    required this.comment,
    required this.authorName,
    required this.createdAt,
  });

  final String id;
  final int rating;
  final String? comment;
  final String authorName;
  final DateTime createdAt;

  factory Review.fromJson(Map<String, dynamic> json) => Review(
        id: json['id'] as String,
        rating: json['rating'] as int,
        comment: json['comment'] as String?,
        authorName: json['author_name'] as String? ?? 'Customer',
        createdAt: DateTime.parse(json['created_at'] as String),
      );
}

/// Whether the signed-in customer may review a store, and why not.
///
/// The rule is the backend's — a review hangs off a delivered order — and it
/// used to speak only through a 403 on submit. That meant the store page had
/// to offer "Write a review" to everyone who could read the page and take it
/// back afterwards, which is the shape of a broken promise. Asking first is
/// what lets the action appear only for people who earned it, and it doubles
/// as the reason the reviews below can be trusted at all.
class ReviewEligibility {
  const ReviewEligibility({required this.canReview, this.reason});

  /// Assumed while the answer is in flight or when the call fails: the action
  /// stays hidden rather than flickering in and being withdrawn. A customer
  /// who has earned a review gets it a beat later; nobody is ever shown a
  /// button that answers with a 403.
  static const unknown = ReviewEligibility(canReview: false);

  final bool canReview;

  /// `no_delivered_order` or `already_reviewed`; null when [canReview], and
  /// null too when we simply haven't been told.
  final String? reason;

  /// One quiet line under the Reviews heading. For a customer who hasn't
  /// ordered this is a trust signal about the reviews they're reading, not a
  /// rejection — so it describes the rule rather than the person.
  String? get note => switch (reason) {
        'no_delivered_order' =>
          'Reviews come from customers who ordered and got it delivered.',
        'already_reviewed' => "You've already reviewed your last order here.",
        _ => null,
      };

  factory ReviewEligibility.fromJson(Map<String, dynamic> json) =>
      ReviewEligibility(
        canReview: json['can_review'] as bool? ?? false,
        reason: json['reason'] as String?,
      );
}

/// One combination of an item's options that the seller has priced —
/// "Large", or "black · M". Mirrors the backend's `VariantRead`.
class ItemVariant {
  const ItemVariant({
    required this.id,
    required this.sku,
    required this.optionValues,
    required this.price,
    required this.stock,
    required this.isActive,
    required this.inStock,
    this.isDefault = false,
  });

  final String id;
  final String sku;

  /// `{"Portion": "Large"}` — the option names are the seller's own words.
  final Map<String, String> optionValues;
  final double price;

  /// How many are left, or null when the seller isn't counting this one.
  /// Null is not zero, and the difference decides whether we say anything
  /// about stock at all.
  final int? stock;
  final bool isActive;
  final bool inStock;

  /// True for the row a flat item carries purely to count its shelf — a phone
  /// shop tracking handsets, not a portion anyone picks. It has no option
  /// values, is never offered as a choice, and exists so that a flat item's
  /// stock has somewhere to live. See [StoreItem.hasOptions].
  final bool isDefault;

  /// How the combination is named to a customer.
  String get label =>
      optionValues.values.where((v) => v.isNotEmpty).join(' · ');

  /// Whether a customer could add this to a cart right now. A variant the
  /// seller has switched off isn't offered; one that is merely out of stock is
  /// offered *and* refused, so the customer can see it exists.
  bool get isBuyable => isActive && inStock;

  /// Worth warning about — few enough left that a customer choosing three
  /// would be told no at checkout.
  bool get isLow => stock != null && stock! > 0 && stock! <= 5;

  factory ItemVariant.fromJson(Map<String, dynamic> json) => ItemVariant(
        id: json['id'] as String,
        sku: json['sku'] as String? ?? '',
        optionValues: {
          for (final e in (json['option_values'] as Map? ?? const {}).entries)
            e.key as String: '${e.value}',
        },
        price: (json['price'] as num).toDouble(),
        stock: (json['stock'] as num?)?.toInt(),
        isActive: json['is_active'] as bool? ?? true,
        // The backend computes in_stock (null stock counts as in stock); if it
        // ever goes missing, fall back to the same rule rather than to false —
        // hiding a sellable item is the worse mistake.
        inStock: json['in_stock'] as bool? ??
            ((json['stock'] as num?)?.toInt() ?? 1) > 0,
        // Falls back to the shape the flag describes: a variant with nothing to
        // choose between is a counter whatever the server called it.
        isDefault: json['is_default'] as bool? ??
            (json['option_values'] as Map? ?? const {}).values.every(
                  (v) => '$v'.isEmpty,
                ),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'sku': sku,
        'option_values': optionValues,
        'price': price,
        'stock': stock,
        'is_active': isActive,
        'in_stock': inStock,
        'is_default': isDefault,
      };
}

/// One axis a customer chooses along — "Portion", with its values in the order
/// the seller listed them.
class ItemOption {
  const ItemOption({
    required this.name,
    required this.values,
  });

  final String name;
  final List<String> values;

  factory ItemOption.fromJson(Map<String, dynamic> json) => ItemOption(
        name: json['name'] as String,
        values: [
          for (final v in (json['selected'] as List? ?? const [])) '$v',
        ],
      );
}

/// One catalog item.
class StoreItem {
  const StoreItem({
    required this.id,
    required this.storeId,
    required this.name,
    required this.description,
    required this.price,
    required this.photoPath,
    required this.category,
    required this.isAvailable,
    this.options = const [],
    this.variants = const [],
  });

  final String id;
  final String storeId;
  final String name;
  final String? description;

  /// The item's own price. For an item with options this is the fallback the
  /// seller set, not what anyone pays — [displayPrice] is the number to show.
  final double price;
  final String? photoPath;
  final String? category;
  final bool isAvailable;

  /// Empty for a flat item, which is still most of the catalog.
  final List<ItemOption> options;
  final List<ItemVariant> variants;

  /// Public URL for this item's photo, or null when it has none. Served by
  /// `GET /stores/items/{id}/photo`.
  String? get photoUrl =>
      photoPath == null ? null : '${AppConfig.apiBaseUrl}/stores/items/$id/photo';

  /// The variants a customer is offered. A variant the seller switched off is
  /// not one of them, and an item whose every variant is off is a flat item
  /// again — which is the honest reading, since there is nothing to choose.
  List<ItemVariant> get sellableVariants =>
      [for (final v in variants) if (v.isActive) v];

  /// The row this item's stock is counted on when it has no options — see
  /// [ItemVariant.isDefault]. Null for the rest of the catalog, including
  /// items that count per option.
  ItemVariant? get stockVariant {
    for (final v in sellableVariants) {
      if (v.isDefault) return v;
    }
    return null;
  }

  /// Whether to make the customer choose something before adding to a cart.
  ///
  /// Not "has variants": a flat item that counts its shelf carries one variant
  /// with nothing in it to pick, and opening a chooser over that would ask the
  /// customer to confirm the only thing on offer.
  bool get hasOptions =>
      sellableVariants.any((v) => !v.isDefault);

  /// The cheapest thing on offer — what a "from GH₵ 35" line quotes.
  double get displayPrice {
    final sellable = sellableVariants;
    if (sellable.isEmpty) return price;
    return sellable.map((v) => v.price).reduce((a, b) => a < b ? a : b);
  }

  /// True when the prices differ, which is the only case where saying "from"
  /// tells the customer anything.
  bool get priceVaries {
    final sellable = sellableVariants;
    return sellable.length > 1 &&
        sellable.any((v) => v.price != sellable.first.price);
  }

  /// Whether anything here can be bought at all. An item with options where
  /// every option is out of stock is sold out, even though `is_available` says
  /// the seller still lists it.
  ///
  /// Keyed off the variants rather than [hasOptions], because a flat item's
  /// stock counter is a variant that can run out: the last handset selling has
  /// to grey the row out the same way the last Large does.
  bool get canOrder =>
      isAvailable &&
      (sellableVariants.isEmpty || sellableVariants.any((v) => v.inStock));

  /// The one variant matching a full set of choices, or null when the seller
  /// never priced that combination.
  ItemVariant? variantFor(Map<String, String> choices) {
    for (final variant in sellableVariants) {
      if (variant.optionValues.length != choices.length) continue;
      var match = true;
      for (final entry in choices.entries) {
        if (variant.optionValues[entry.key] != entry.value) {
          match = false;
          break;
        }
      }
      if (match) return variant;
    }
    return null;
  }

  factory StoreItem.fromJson(Map<String, dynamic> json) => StoreItem(
        id: json['id'] as String,
        storeId: json['store_id'] as String,
        name: json['name'] as String,
        description: json['description'] as String?,
        price: (json['price'] as num).toDouble(),
        photoPath: json['photo_path'] as String?,
        category: json['category'] as String?,
        isAvailable: json['is_available'] as bool? ?? true,
        options: [
          for (final o in (json['attribute_selection'] as List? ?? const []))
            ItemOption.fromJson(o as Map<String, dynamic>),
        ],
        variants: [
          for (final v in (json['variants'] as List? ?? const []))
            ItemVariant.fromJson(v as Map<String, dynamic>),
        ],
      );

  /// Round-trips through [StoreItem.fromJson], so a cart written to disk can
  /// be read back by the same parser the API responses use. Wire-shaped keys
  /// rather than Dart-shaped ones for exactly that reason.
  ///
  /// The variant list is deliberately *not* written: a cart line already
  /// carries the one variant it is for, and persisting the other eleven would
  /// grow the saved cart for nothing.
  Map<String, dynamic> toJson() => {
        'id': id,
        'store_id': storeId,
        'name': name,
        'description': description,
        'price': price,
        'photo_path': photoPath,
        'is_available': isAvailable,
      };
}

/// A catalog item in a cross-store list (search / feed). Carries its store's
/// identity so a result can show which shop it's from and link to it.
class SearchItem {
  const SearchItem({
    required this.id,
    required this.storeId,
    required this.storeName,
    required this.name,
    required this.description,
    required this.price,
    required this.photoPath,
    required this.category,
    this.priceVaries = false,
  });

  final String id;
  final String storeId;
  final String storeName;
  final String name;
  final String? description;

  /// The cheapest thing on offer — the backend already resolves this across
  /// the item's options, so a search result and the store page agree.
  final double price;

  /// True when the item's options cost different amounts, and the price above
  /// is therefore a floor rather than the price.
  final bool priceVaries;
  final String? photoPath;
  final String? category;

  String? get photoUrl =>
      photoPath == null ? null : '${AppConfig.apiBaseUrl}/stores/items/$id/photo';

  factory SearchItem.fromJson(Map<String, dynamic> json) => SearchItem(
        id: json['id'] as String,
        storeId: json['store_id'] as String,
        storeName: json['store_name'] as String,
        name: json['name'] as String,
        description: json['description'] as String?,
        price: (json['price'] as num).toDouble(),
        priceVaries: json['price_varies'] as bool? ?? false,
        photoPath: json['photo_path'] as String?,
        category: json['category'] as String?,
      );
}

/// A store with its available catalog — the store-detail payload.
class StoreDetail {
  const StoreDetail({required this.store, required this.items});

  final Store store;
  final List<StoreItem> items;

  factory StoreDetail.fromJson(Map<String, dynamic> json) => StoreDetail(
        store: Store.fromJson(json),
        items: ((json['items'] as List<dynamic>?) ?? [])
            .map((e) => StoreItem.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

/// Where an order is in its lifecycle. Wire values match the backend's
/// `OrderStatus`.
enum OrderStatus {
  placed,
  accepted,
  preparing,
  ready,
  outForDelivery,
  delivered,
  cancelled;

  static OrderStatus fromWire(String value) => switch (value) {
        'accepted' => OrderStatus.accepted,
        'preparing' => OrderStatus.preparing,
        'ready' => OrderStatus.ready,
        'out_for_delivery' => OrderStatus.outForDelivery,
        'delivered' => OrderStatus.delivered,
        'cancelled' => OrderStatus.cancelled,
        _ => OrderStatus.placed,
      };

  /// Plain, customer-facing wording — no jargon.
  String get label => switch (this) {
        OrderStatus.placed => 'Order placed',
        OrderStatus.accepted => 'Accepted',
        OrderStatus.preparing => 'Being prepared',
        OrderStatus.ready => 'Finding a rider',
        OrderStatus.outForDelivery => 'On the way',
        OrderStatus.delivered => 'Delivered',
        OrderStatus.cancelled => 'Cancelled',
      };

  /// What the customer should expect next. The label says where the order is;
  /// this says what that means for them, which is the question the label
  /// leaves open.
  String get detail => switch (this) {
        OrderStatus.placed => 'Waiting for the store to accept it.',
        OrderStatus.accepted => 'The store is getting your order ready.',
        OrderStatus.preparing => 'Your order is being put together now.',
        OrderStatus.ready => "It's packed. We're finding a rider to bring it.",
        OrderStatus.outForDelivery => 'A rider is bringing it to you.',
        OrderStatus.delivered => 'Delivered. Enjoy.',
        OrderStatus.cancelled => 'This order was cancelled.',
      };

  bool get isTerminal =>
      this == OrderStatus.delivered || this == OrderStatus.cancelled;

  /// Position in [orderTimelineSteps], or null for a status that isn't on the
  /// line at all (cancelled).
  int? get timelineIndex {
    final i = orderTimelineSteps.indexOf(this);
    return i == -1 ? null : i;
  }
}

/// The happy path through a marketplace order, in order. Cancelled is an exit
/// from the sequence rather than a point on it, so it isn't here — the status
/// screen shows a cancelled order its own way.
const orderTimelineSteps = [
  OrderStatus.placed,
  OrderStatus.accepted,
  OrderStatus.preparing,
  OrderStatus.ready,
  OrderStatus.outForDelivery,
  OrderStatus.delivered,
];

/// One line of a placed order (a snapshot from order time).
class OrderLine {
  const OrderLine({
    required this.name,
    required this.unitPrice,
    required this.quantity,
    required this.lineTotal,
    this.optionValues = const {},
  });

  final String name;
  final double unitPrice;
  final int quantity;
  final double lineTotal;

  /// Which combination was bought, snapshotted at order time. Empty for a flat
  /// item. Stored on the order rather than read back through the variant so a
  /// receipt still says "Large" after the seller renames or deletes the option.
  final Map<String, String> optionValues;

  /// "Jollof rice · Large" — the name as it should appear on a receipt.
  String get label {
    final chosen = optionValues.values.where((v) => v.isNotEmpty).join(' · ');
    return chosen.isEmpty ? name : '$name · $chosen';
  }

  factory OrderLine.fromJson(Map<String, dynamic> json) => OrderLine(
        name: json['name'] as String,
        unitPrice: (json['unit_price'] as num).toDouble(),
        quantity: json['quantity'] as int,
        lineTotal: (json['line_total'] as num).toDouble(),
        optionValues: {
          for (final e in (json['option_values'] as Map? ?? const {}).entries)
            e.key as String: '${e.value}',
        },
      );
}

/// A placed marketplace order, as the customer sees it.
class ShopOrder {
  const ShopOrder({
    required this.id,
    required this.storeId,
    required this.storeName,
    required this.status,
    required this.itemSubtotal,
    required this.deliveryFare,
    required this.total,
    required this.deliveryId,
    required this.dropoffAddress,
    required this.createdAt,
    required this.items,
  });

  final String id;
  final String storeId;
  final String storeName;
  final OrderStatus status;
  final double itemSubtotal;
  final double deliveryFare;
  final double total;

  /// The delivery carrying this order, once the seller marks it ready. Null
  /// until then; the app tracks it via the existing /track/{id} channel.
  final String? deliveryId;
  final String dropoffAddress;
  final DateTime createdAt;
  final List<OrderLine> items;

  factory ShopOrder.fromJson(Map<String, dynamic> json) => ShopOrder(
        id: json['id'] as String,
        storeId: json['store_id'] as String? ?? '',
        storeName: json['store_name'] as String,
        status: OrderStatus.fromWire(json['status'] as String),
        itemSubtotal: (json['item_subtotal'] as num).toDouble(),
        deliveryFare: (json['delivery_fare'] as num).toDouble(),
        total: (json['total'] as num).toDouble(),
        deliveryId: json['delivery_id'] as String?,
        dropoffAddress: json['dropoff_address'] as String,
        createdAt: DateTime.parse(json['created_at'] as String),
        items: ((json['items'] as List<dynamic>?) ?? [])
            .map((e) => OrderLine.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

/// The cost preview shown at checkout before an order is committed.
class OrderQuote {
  const OrderQuote({
    required this.itemSubtotal,
    required this.deliveryFare,
    required this.total,
    required this.distanceKm,
  });

  final double itemSubtotal;
  final double deliveryFare;
  final double total;
  final double distanceKm;

  factory OrderQuote.fromJson(Map<String, dynamic> json) => OrderQuote(
        itemSubtotal: (json['item_subtotal'] as num).toDouble(),
        deliveryFare: (json['delivery_fare'] as num).toDouble(),
        total: (json['total'] as num).toDouble(),
        distanceKm: (json['distance_km'] as num).toDouble(),
      );
}
