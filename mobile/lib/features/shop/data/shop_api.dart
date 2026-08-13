import 'package:dio/dio.dart';

import '../domain/entities.dart';

/// HTTP data source for stores, catalog and marketplace orders.
///
/// Like the other API clients, it takes a [Dio] and returns domain entities;
/// errors are normalized centrally by the Dio interceptor, so there is no
/// try/catch here.
class ShopApi {
  ShopApi(this._dio);

  final Dio _dio;

  Future<List<Store>> listStores({
    String? category,
    double? lat,
    double? lng,
  }) async {
    final response = await _dio.get<List<dynamic>>(
      '/stores',
      queryParameters: {
        if (category != null) 'category': category,
        if (lat != null) 'lat': lat,
        if (lng != null) 'lng': lng,
      },
    );
    return (response.data ?? [])
        .map((e) => Store.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<List<SearchItem>> searchItems(String query, {String? category}) async {
    final response = await _dio.get<List<dynamic>>(
      '/discovery/search',
      queryParameters: {'q': query, if (category != null) 'category': category},
    );
    return (response.data ?? [])
        .map((e) => SearchItem.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<List<SearchItem>> itemFeed({String? category}) async {
    final response = await _dio.get<List<dynamic>>(
      '/discovery/feed',
      queryParameters: {if (category != null) 'category': category},
    );
    return (response.data ?? [])
        .map((e) => SearchItem.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<StoreDetail> getStore(String id) async {
    final response = await _dio.get<Map<String, dynamic>>('/stores/$id');
    return StoreDetail.fromJson(response.data!);
  }

  Future<OrderQuote> quote(Map<String, dynamic> payload) async {
    final response =
        await _dio.post<Map<String, dynamic>>('/orders/quote', data: payload);
    return OrderQuote.fromJson(response.data!);
  }

  Future<ShopOrder> placeOrder(Map<String, dynamic> payload) async {
    final response =
        await _dio.post<Map<String, dynamic>>('/orders', data: payload);
    return ShopOrder.fromJson(response.data!);
  }

  Future<List<ShopOrder>> listOrders() async {
    final response = await _dio.get<List<dynamic>>('/orders');
    return (response.data ?? [])
        .map((e) => ShopOrder.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<ShopOrder> getOrder(String id) async {
    final response = await _dio.get<Map<String, dynamic>>('/orders/$id');
    return ShopOrder.fromJson(response.data!);
  }

  Future<ShopOrder> cancelOrder(String id) async {
    final response =
        await _dio.post<Map<String, dynamic>>('/orders/$id/cancel');
    return ShopOrder.fromJson(response.data!);
  }

  Future<List<Review>> listReviews(String storeId) async {
    final response =
        await _dio.get<List<dynamic>>('/stores/$storeId/reviews');
    return (response.data ?? [])
        .map((e) => Review.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Whether this customer may review [storeId] right now. Small enough to
  /// ask on the store page; it is what keeps the review action off the screen
  /// of someone who would only get a 403 for tapping it.
  Future<ReviewEligibility> reviewEligibility(String storeId) async {
    final response = await _dio.get<Map<String, dynamic>>(
      '/stores/$storeId/reviews/eligibility',
    );
    return ReviewEligibility.fromJson(response.data!);
  }

  Future<Review> createReview(
    String storeId, {
    required int rating,
    String? comment,
  }) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/stores/$storeId/reviews',
      data: {'rating': rating, if (comment != null) 'comment': comment},
    );
    return Review.fromJson(response.data!);
  }
}
