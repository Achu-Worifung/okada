/// Runtime configuration supplied at build time via `--dart-define`.
///
/// Keeping these in one typed place means no widget reads environment values
/// directly. Override with:
///   flutter run --dart-define=API_BASE_URL=http://localhost:8000/api/v1
class AppConfig {
  const AppConfig._();

  /// REST base, e.g. `http://localhost:8000/api/v1`.
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://localhost:8000/api/v1',
  );

  /// WebSocket origin, e.g. `ws://localhost:8000/api/v1`.
  static const String wsBaseUrl = String.fromEnvironment(
    'WS_BASE_URL',
    defaultValue: 'ws://localhost:8000/api/v1',
  );
}
