import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Remembers the user's appearance preference across launches.
///
/// Stored as the mode's name rather than its index so that reordering
/// [ThemeMode] upstream can't silently flip a user's saved choice, and an
/// unreadable value falls back to following the system rather than guessing.
class ThemeStorage {
  ThemeStorage([FlutterSecureStorage? storage])
      : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'soma_theme_mode';
  final FlutterSecureStorage _storage;

  Future<ThemeMode> read() async {
    final saved = await _storage.read(key: _key);
    return switch (saved) {
      'light' => ThemeMode.light,
      'dark' => ThemeMode.dark,
      _ => ThemeMode.system,
    };
  }

  Future<void> write(ThemeMode mode) =>
      _storage.write(key: _key, value: mode.name);
}
