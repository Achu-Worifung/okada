import '../../core/config/app_config.dart';

/// Resolves a stored media path (`logo_path`, `photo_path`) to something
/// [Image.network] can fetch.
///
/// The backend stores these as opaque strings. A path that already carries a
/// scheme is used as-is (an object-store or CDN URL); anything else is treated
/// as relative to the API *origin* rather than the versioned API base, because
/// uploads are files, not endpoints.
///
/// Returns null for null, empty, or whitespace-only paths so call sites have
/// exactly one "no image" case to handle rather than three.
String? mediaUrl(String? path) {
  final trimmed = path?.trim();
  if (trimmed == null || trimmed.isEmpty) return null;
  if (trimmed.startsWith('http://') || trimmed.startsWith('https://')) {
    return trimmed;
  }
  final base = Uri.tryParse(AppConfig.apiBaseUrl);
  if (base == null) return null;
  return base.replace(path: '/${trimmed.replaceFirst(RegExp(r'^/+'), '')}')
      .toString();
}
