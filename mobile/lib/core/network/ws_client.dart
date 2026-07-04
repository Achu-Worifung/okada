import 'package:web_socket_channel/web_socket_channel.dart';

import '../config/app_config.dart';

/// Opens authenticated WebSocket streams for live delivery tracking and, on the
/// rider side, incoming job offers.
class WsClient {
  /// Connects to `/track/{deliveryId}` and returns the raw message stream.
  WebSocketChannel trackDelivery(String deliveryId, String token) {
    final uri = Uri.parse('${AppConfig.wsBaseUrl}/track/$deliveryId?token=$token');
    return WebSocketChannel.connect(uri);
  }

  /// Connects to `/ws/rider` to receive job offers for the authenticated rider.
  WebSocketChannel trackRider(String token) {
    final uri = Uri.parse('${AppConfig.wsBaseUrl}/ws/rider?token=$token');
    return WebSocketChannel.connect(uri);
  }
}
