import 'dart:async';
import 'dart:js_interop';
import 'dart:js_interop_unsafe';

import 'package:web/web.dart' as web;

/// Whether `window.google.maps` exists. Probed defensively — when the SDK never
/// loaded `google` is undefined, and reaching straight for `google.maps` is what
/// throws "Cannot read properties of undefined (reading 'maps')".
bool get mapsSdkReady {
  final google = globalContext['google'];
  return google.isA<JSObject>() && (google as JSObject).has('maps');
}

/// Google calls this global when it rejects the key. Without it a bad key is
/// silent: the SDK still loads and `Map`/`Marker` still construct, so nothing
/// throws and the map area simply renders blank.
@JS('gm_authFailure')
external set _gmAuthFailure(JSFunction value);

/// Injects the Google Maps JS SDK `<script>` at runtime with the given key and
/// resolves once it has loaded (or failed — we never block app startup on it).
Future<void> loadMapsSdk(String apiKey) async {
  if (apiKey.isEmpty) {
    web.console.warn(
      'MAP_SDK_API is empty — the Maps SDK was not loaded and the map will '
      'render blank. Pass --dart-define=MAP_SDK_API=<key> (see docs/MAPS.md).'
          .toJS,
    );
    return;
  }
  if (web.document.querySelector('script[data-maps-sdk]') != null) return;

  _gmAuthFailure = (() {
    web.console.error(
      'Google Maps rejected the MAP_SDK_API key — the map will render blank. '
      'Check the key is valid, that the Maps JavaScript API is enabled for it, '
      'and that any HTTP-referrer restriction allows this origin.'.toJS,
    );
  }).toJS;

  final done = Completer<void>();
  void finish() {
    if (!done.isCompleted) done.complete();
  }

  final script =
      web.document.createElement('script') as web.HTMLScriptElement
        ..src = 'https://maps.googleapis.com/maps/api/js?key=$apiKey'
        ..async = true
        ..defer = true;
  script.setAttribute('data-maps-sdk', 'true');
  final onSettled = ((web.Event _) => finish()).toJS;
  script.addEventListener('load', onSettled);
  script.addEventListener('error', onSettled);
  web.document.head!.appendChild(script);

  return done.future;
}
