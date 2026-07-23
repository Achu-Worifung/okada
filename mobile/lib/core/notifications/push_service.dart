import 'dart:io' show Platform;

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';

import 'local_notifications.dart';
import 'notifications_api.dart';

/// Registers the device for push and keeps its FCM token synced with the backend.
///
/// Entirely fail-soft: if Firebase isn't configured for a platform, permission is
/// denied, or the network is down, nothing throws — push is a convenience layer
/// on top of the WebSocket, never a hard dependency.
class PushService {
  PushService(this._api);

  final NotificationsApi _api;
  bool _wired = false;
  bool _handlersWired = false;

  /// Called once the user is authenticated. Requests permission (idempotent),
  /// registers the current token, and keeps it fresh on rotation.
  Future<void> syncToken() async {
    try {
      final messaging = FirebaseMessaging.instance;
      await messaging.requestPermission();

      final token = await messaging.getToken();
      if (token != null) {
        await _api.registerDevice(token, _platform());
      }

      if (!_wired) {
        _wired = true;
        messaging.onTokenRefresh.listen((t) {
          _api.registerDevice(t, _platform()).catchError((_) {});
        });
      }
    } catch (_) {
      // No Firebase, no permission, or offline — carry on without push.
    }
  }

  /// Wire message display and tap routing. Called once from the app shell.
  ///
  /// - Foreground messages are shown as local notifications (Android shows
  ///   nothing for them by default), and reported to [onForeground] so the
  ///   in-app inbox badge can refresh.
  /// - Tapping a notification — foreground, background, or cold start — hands
  ///   the message's data payload to [onOpened] for navigation.
  void wireMessageHandlers({
    required void Function(Map<String, dynamic> data) onOpened,
    void Function(Map<String, dynamic> data)? onForeground,
  }) {
    if (_handlersWired) return;
    _handlersWired = true;
    try {
      LocalNotifications.instance.onTap = onOpened;
      FirebaseMessaging.onMessage.listen((message) {
        LocalNotifications.instance.show(message);
        onForeground?.call(message.data);
      });
      FirebaseMessaging.onMessageOpenedApp.listen((message) {
        onOpened(message.data);
      });
      FirebaseMessaging.instance.getInitialMessage().then((message) {
        if (message != null) onOpened(message.data);
      }).catchError((_) {});
    } catch (_) {
      // No Firebase on this platform/build — notifications stay silent.
    }
  }

  String _platform() {
    if (kIsWeb) return 'web';
    if (Platform.isIOS) return 'ios';
    return 'android';
  }
}
