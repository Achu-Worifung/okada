import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../network/dio_client.dart';
import '../network/ws_client.dart';
import '../storage/token_storage.dart';

/// Application-wide singletons composed via Riverpod (the DI container).
final tokenStorageProvider = Provider<TokenStorage>((ref) => TokenStorage());

final dioProvider = Provider<Dio>(
  (ref) => DioClient.create(ref.read(tokenStorageProvider)),
);

final wsClientProvider = Provider<WsClient>((ref) => WsClient());
