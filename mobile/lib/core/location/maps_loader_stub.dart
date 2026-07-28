/// Non-web platforms configure the Maps SDK natively, so there is nothing to
/// load at runtime.
Future<void> loadMapsSdk(String apiKey) async {}

/// Always true off the web: the SDK is linked into the native app.
bool get mapsSdkReady => true;
