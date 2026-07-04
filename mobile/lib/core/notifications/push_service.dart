import 'dart:io' show Platform;

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';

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

  String _platform() {
    if (kIsWeb) return 'web';
    if (Platform.isIOS) return 'ios';
    return 'android';
  }
}
