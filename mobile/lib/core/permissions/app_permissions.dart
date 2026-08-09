import 'package:permission_handler/permission_handler.dart';

/// What the OS actually said, collapsed to the four answers the UI has a
/// distinct response for.
///
/// `permission_handler` reports eight statuses, and the difference between
/// `limited`, `provisional` and `granted` — or between `restricted` and
/// `permanentlyDenied` — changes nothing about what we draw. What does change
/// the screen is whether asking again can still raise a dialog:
///
/// - [granted]  — we have it; stop asking.
/// - [denied]   — asked and refused, but the OS will show the dialog again.
/// - [blocked]  — asking is a no-op. Android returns this after the second
///   refusal, and `request()` then completes *immediately with no dialog*.
///   Any button that still says "Turn on location" here is lying: the only
///   route left is the system settings app.
/// - [unavailable] — the platform has no such permission and the plugin threw
///   (web, and some desktop targets). Treated as "nothing to ask for" rather
///   than as a failure, matching the fail-soft posture of LocationService and
///   PushService.
enum PermissionState { granted, denied, blocked, unavailable }

/// Thin, injectable wrapper over `permission_handler`.
///
/// It exists for two reasons. First, so screens can branch on [PermissionState]
/// instead of re-deriving "can I still ask?" from four booleans at every call
/// site. Second, so it can be overridden in tests — the plugin throws
/// `MissingPluginException` under `flutter test`, which is exactly the path
/// [unavailable] models, but a test that wants to drive the *granted* or
/// *blocked* branch needs a seam.
class AppPermissions {
  const AppPermissions();

  /// The current state without prompting. Used to skip a primer for a
  /// permission the user already granted, and to re-read the answer after a
  /// trip to the system settings app.
  Future<PermissionState> status(Permission permission) async {
    try {
      return _map(await permission.status);
    } catch (_) {
      return PermissionState.unavailable;
    }
  }

  /// Prompt, and report what came back. Note that this can return without ever
  /// showing a dialog — see [PermissionState.blocked].
  Future<PermissionState> request(Permission permission) async {
    try {
      return _map(await permission.request());
    } catch (_) {
      return PermissionState.unavailable;
    }
  }

  /// Open this app's page in the system settings app. The only way out of
  /// [PermissionState.blocked]. Returns false if the platform can't do it.
  Future<bool> openSettings() async {
    try {
      return await openAppSettings();
    } catch (_) {
      return false;
    }
  }

  PermissionState _map(PermissionStatus status) {
    if (status.isGranted || status.isLimited || status.isProvisional) {
      return PermissionState.granted;
    }
    if (status.isPermanentlyDenied || status.isRestricted) {
      return PermissionState.blocked;
    }
    return PermissionState.denied;
  }
}
