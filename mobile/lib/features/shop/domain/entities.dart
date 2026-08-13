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
        isOpen: json['is_open'] as bool? ?? false,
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
  });

  final String id;
  final String storeId;
  final String name;
  final String? description;
  final double price;
  final String? photoPath;
  final String? category;
  final bool isAvailable;

  /// Public URL for this item's photo, or null when it has none. Served by
  /// `GET /stores/items/{id}/photo`.
  String? get photoUrl =>
      photoPath == null ? null : '${AppConfig.apiBaseUrl}/stores/items/$id/photo';

  factory StoreItem.fromJson(Map<String, dynamic> json) => StoreItem(
        id: json['id'] as String,
        storeId: json['store_id'] as String,
        name: json['name'] as String,
        description: json['description'] as String?,
        price: (json['price'] as num).toDouble(),
        photoPath: json['photo_path'] as String?,
        category: json['category'] as String?,
        isAvailable: json['is_available'] as bool? ?? true,
      );

  /// Round-trips through [StoreItem.fromJson], so a cart written to disk can
  /// be read back by the same parser the API responses use. Wire-shaped keys
  /// rather than Dart-shaped ones for exactly that reason.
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
  });

  final String id;
  final String storeId;
  final String storeName;
  final String name;
  final String? description;
  final double price;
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
  });

  final String name;
  final double unitPrice;
  final int quantity;
  final double lineTotal;

  factory OrderLine.fromJson(Map<String, dynamic> json) => OrderLine(
        name: json['name'] as String,
        unitPrice: (json['unit_price'] as num).toDouble(),
        quantity: json['quantity'] as int,
        lineTotal: (json['line_total'] as num).toDouble(),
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
