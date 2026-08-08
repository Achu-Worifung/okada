import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Remembers how far through the Terms of Service a reader had got, so an
/// interrupted read resumes instead of starting over.
///
/// The terms run to nineteen sections — several minutes of reading on a phone,
/// which is longer than an interruption-prone user gets in one sitting. Losing
/// that on a call or a cold start is what drives people to look for a way
/// around the gate rather than through it.
///
/// Two deliberate choices:
///
/// Progress is stored as a **fraction** of the scrollable extent, not a pixel
/// offset. The same document is a different height at 100% and 200% system font
/// size, and a pixel offset restored into the wrong layout either loses the
/// reader's place or — much worse — clamps to the bottom and unlocks the gate
/// on text they never saw.
///
/// It is stored **against the version it was measured on**. A bump to
/// [termsVersion] makes the old position meaningless, and resuming into a
/// different document would let someone reach the end of terms they were never
/// shown. A stale entry is ignored rather than reused.
class TermsProgressStorage {
  TermsProgressStorage([FlutterSecureStorage? storage])
      : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'soma_terms_read_progress';
  final FlutterSecureStorage _storage;

  /// The saved read position for [version] as a 0–1 fraction, or null when
  /// nothing was saved for this exact version.
  Future<double?> read(String version) async {
    final raw = await _storage.read(key: _key);
    if (raw == null) return null;
    final sep = raw.indexOf('|');
    if (sep <= 0 || raw.substring(0, sep) != version) return null;
    final fraction = double.tryParse(raw.substring(sep + 1));
    if (fraction == null || fraction.isNaN) return null;
    return fraction.clamp(0.0, 1.0);
  }

  Future<void> write(String version, double fraction) =>
      _storage.write(key: _key, value: '$version|$fraction');

  Future<void> clear() => _storage.delete(key: _key);
}
