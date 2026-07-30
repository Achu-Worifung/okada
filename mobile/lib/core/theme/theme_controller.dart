import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../storage/theme_storage.dart';

final themeStorageProvider = Provider<ThemeStorage>((ref) => ThemeStorage());

/// The preference as it was on disk at launch.
///
/// Overridden in `main()` with the value read before the first frame. Reading
/// it asynchronously inside the controller instead would paint one frame of the
/// system scheme before snapping to the user's choice — a light flash on every
/// cold start for anyone who picked dark. Defaulting to
/// [ThemeMode.system] here keeps tests and previews working without the
/// override.
final initialThemeModeProvider = Provider<ThemeMode>((ref) => ThemeMode.system);

/// The active appearance preference. `system` defers to the OS setting, which
/// stays the default: most users never open this, and following the phone is
/// the behaviour they already expect.
final themeModeProvider =
    NotifierProvider<ThemeModeController, ThemeMode>(ThemeModeController.new);

class ThemeModeController extends Notifier<ThemeMode> {
  @override
  ThemeMode build() => ref.read(initialThemeModeProvider);

  /// Applies the choice immediately, then persists it. The write is not awaited
  /// by the UI on purpose: on a slow device the scheme should flip on tap, not
  /// after a round trip to secure storage.
  Future<void> select(ThemeMode mode) async {
    if (mode == state) return;
    state = mode;
    await ref.read(themeStorageProvider).write(mode);
  }
}
