/// Loads the Google Maps JavaScript SDK on web using a key supplied at build
/// time, so the key never lives in `web/index.html`. A no-op on Android/other
/// platforms, where the SDK is configured natively.
library;

export 'maps_loader_stub.dart'
    if (dart.library.html) 'maps_loader_web.dart';
