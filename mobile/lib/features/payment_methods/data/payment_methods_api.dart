import 'package:dio/dio.dart';

import '../domain/payment_method.dart';

/// HTTP data source for saved Mobile Money payment methods.
class PaymentMethodsApi {
  PaymentMethodsApi(this._dio);

  final Dio _dio;

  Future<List<SavedPaymentMethod>> list() async {
    final response = await _dio.get<List<dynamic>>('/payment-methods');
    return (response.data ?? [])
        .map((e) => SavedPaymentMethod.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<SavedPaymentMethod> create({
    required MomoProvider provider,
    required String phone,
    required String accountName,
    bool isDefault = false,
  }) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/payment-methods',
      data: {
        'provider': provider.wire,
        'phone': phone,
        'account_name': accountName,
        'is_default': isDefault,
      },
    );
    return SavedPaymentMethod.fromJson(response.data!);
  }

  Future<void> delete(String id) async {
    await _dio.delete<void>('/payment-methods/$id');
  }

  Future<SavedPaymentMethod> setDefault(String id) async {
    final response =
        await _dio.post<Map<String, dynamic>>('/payment-methods/$id/default');
    return SavedPaymentMethod.fromJson(response.data!);
  }
}
