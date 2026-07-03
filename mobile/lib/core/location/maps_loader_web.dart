import 'dart:async';
import 'dart:js_interop';

import 'package:web/web.dart' as web;

/// Injects the Google Maps JS SDK `<script>` at runtime with the given key and
/// resolves once it has loaded (or failed — we never block app startup on it).
Future<void> loadMapsSdk(String apiKey) async {
  if (apiKey.isEmpty) return;
  if (web.document.querySelector('script[data-maps-sdk]') != null) return;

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
