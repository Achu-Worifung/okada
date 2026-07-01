import 'package:web_socket_channel/web_socket_channel.dart';

import '../config/app_config.dart';

/// Opens authenticated WebSocket streams for live delivery tracking.
class WsClient {
  /// Connects to `/track/{deliveryId}` and returns the raw message stream.
  WebSocketChannel trackDelivery(String deliveryId, String token) {
    final uri = Uri.parse('${AppConfig.wsBaseUrl}/track/$deliveryId?token=$token');
    return WebSocketChannel.connect(uri);
  }
}
