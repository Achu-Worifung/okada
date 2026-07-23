import 'package:dio/dio.dart';

import '../domain/verification.dart';

/// HTTP data source for rider verification.
class VerificationApi {
  VerificationApi(this._dio);

  final Dio _dio;

  Future<Verification> fetch() async {
    final response =
        await _dio.get<Map<String, dynamic>>('/riders/verification');
    return Verification.fromJson(response.data!);
  }

  /// Upload (or replace) one document. [bytes] are the picked image/PDF.
  Future<RiderDocument> upload(
    DocType type, {
    required List<int> bytes,
    required String filename,
  }) async {
    final form = FormData.fromMap({
      'file': MultipartFile.fromBytes(bytes, filename: filename),
    });
    final response = await _dio.put<Map<String, dynamic>>(
      '/riders/verification/documents/${type.wire}',
      data: form,
    );
    return RiderDocument.fromJson(response.data!);
  }
}
