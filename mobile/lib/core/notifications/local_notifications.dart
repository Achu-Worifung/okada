import 'dart:convert';

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

/// Shows push messages as system notifications while the app is foregrounded
/// (Android renders nothing for foreground FCM messages by itself) and owns the
/// Android notification channels.
///
/// Fail-soft like [PushService]: any platform/plugin error is swallowed —
/// notifications are a convenience layer, never load-bearing.
class LocalNotifications {
  LocalNotifications._();

  static final LocalNotifications instance = LocalNotifications._();

  static const _offersChannel = AndroidNotificationChannel(
    'delivery_offers',
    'Delivery offers',
    description: 'New delivery requests while you are online as a rider.',
    importance: Importance.max,
  );

  static const _updatesChannel = AndroidNotificationChannel(
    'delivery_updates',
    'Delivery updates',
    description: 'Status updates for your deliveries.',
  );

  final _plugin = FlutterLocalNotificationsPlugin();
  bool _ready = false;
  void Function(Map<String, dynamic> data)? _onTap;

  /// Initialise the plugin and create the channels. Safe to call on any
  /// platform; simply does nothing where local notifications aren't available.
  Future<void> init() async {
    if (kIsWeb) return;
    try {
      await _plugin.initialize(
        const InitializationSettings(
          android: AndroidInitializationSettings('@mipmap/ic_launcher'),
          iOS: DarwinInitializationSettings(),
        ),
        onDidReceiveNotificationResponse: (response) {
          final payload = response.payload;
          if (payload == null || payload.isEmpty) return;
          try {
            _onTap?.call(Map<String, dynamic>.from(jsonDecode(payload) as Map));
          } catch (_) {}
        },
      );
      final android = _plugin.resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin>();
      await android?.createNotificationChannel(_offersChannel);
      await android?.createNotificationChannel(_updatesChannel);
      _ready = true;
    } catch (_) {
      // No plugin on this platform/build — carry on without local display.
    }
  }

  /// Route notification taps (set once from the app shell).
  set onTap(void Function(Map<String, dynamic> data) handler) => _onTap = handler;

  /// Display a foreground FCM message on the channel the backend chose.
  Future<void> show(RemoteMessage message) async {
    if (!_ready) return;
    try {
      final notification = message.notification;
      final title = notification?.title ?? message.data['title'] as String?;
      final body = notification?.body ?? message.data['body'] as String?;
      if (title == null && body == null) return;

      final channel = message.data['channel'] == _offersChannel.id
          ? _offersChannel
          : _updatesChannel;
      await _plugin.show(
        message.hashCode,
        title,
        body,
        NotificationDetails(
          android: AndroidNotificationDetails(
            channel.id,
            channel.name,
            channelDescription: channel.description,
            importance: channel.importance,
            priority: channel.id == _offersChannel.id
                ? Priority.high
                : Priority.defaultPriority,
          ),
          iOS: const DarwinNotificationDetails(),
        ),
        payload: jsonEncode(message.data),
      );
    } catch (_) {}
  }
}
