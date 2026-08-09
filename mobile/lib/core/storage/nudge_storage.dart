import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Remembers which in-context prompts the user has waved off, so a nudge is
/// offered once and then stays gone.
///
/// A nudge that reappears on every delivery is an ad. The permission itself is
/// still reachable from Account afterwards — dismissing the nudge closes the
/// interruption, not the door.
class NudgeStorage {
  NudgeStorage([FlutterSecureStorage? storage])
      : _storage = storage ?? const FlutterSecureStorage();

  static const _pushNudgeKey = 'soma_push_nudge_dismissed';
  final FlutterSecureStorage _storage;

  Future<bool> pushNudgeDismissed() async {
    try {
      return await _storage.read(key: _pushNudgeKey) == 'true';
    } catch (_) {
      // No secure storage on this platform/build. Erring toward "not
      // dismissed" shows a dismissible row; erring the other way would hide a
      // permission the user has no other prompt for.
      return false;
    }
  }

  Future<void> dismissPushNudge() async {
    try {
      await _storage.write(key: _pushNudgeKey, value: 'true');
    } catch (_) {
      // Dismissal is a convenience, not state the app depends on.
    }
  }
}
