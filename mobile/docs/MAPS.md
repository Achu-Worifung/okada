# Maps & Location

How the Soma mobile app renders maps and reads the user's location.

## Overview

The in-app map is rendered with the **Google Maps SDK** (`google_maps_flutter`)
using a Google Maps Platform API key. The map shows the user's live location (blue
dot) and, during a booking/delivery, the pickup and dropoff pins with a connecting
route line.

Device location is read with **`geolocator`** to center the camera on the user when
the map opens.

## Architecture

| Piece | File |
| --- | --- |
| Map widget (Google Maps) | `lib/shared/widgets/soma_map.dart` |
| Location reader (geolocator wrapper) | `lib/core/location/location_service.dart` |
| DI registration | `lib/core/providers/providers.dart` (`locationServiceProvider`) |
| Android key injection | `android/app/build.gradle.kts` + `android/app/src/main/AndroidManifest.xml` |

### `SomaMap` widget

A single reusable `GoogleMap` widget with a stable API used across the app:

```dart
SomaMap({ LatLng? pickup, LatLng? dropoff, LatLng? center, bool interactive = true })
```

- Shows the blue **"my location"** dot (`myLocationEnabled`) and a recenter button.
- With **no route**, it reads the current location on open and centers there
  (falls back to `SomaMap.accra` if location is unavailable).
- With a **pickup + dropoff**, it draws both markers and a straight route polyline,
  and fits the camera to both points.
- `interactive: false` disables pan/zoom gestures for preview contexts.

`LatLng` comes from `package:google_maps_flutter/google_maps_flutter.dart` — this is
the shared coordinate type across the app.

Call sites: `home_screen.dart` (full-screen, user-centered),
`route_screen.dart` (pickup/dropoff preview), `tracking_screen.dart` (live delivery).

### `LocationService`

Thin wrapper over `geolocator` that returns the current position as a `LatLng`, or
`null` when location is denied/unavailable so callers can fall back gracefully. The
OS permission is primed during post-signup onboarding
(`permission_onboarding_screen.dart`), and re-checked here at use time.

## The API key (`MAP_SDK_API`)

The key lives server-side in `backend/.env` as `MAP_SDK_API`. It is **never
committed** to the mobile source; each platform receives it separately at build time.

**Android** — injected via Gradle into the manifest:

1. `android/local.properties` (git-ignored) holds `MAP_SDK_API=...`.
2. `android/app/build.gradle.kts` reads it into a manifest placeholder:
   `manifestPlaceholders["MAPS_API_KEY"] = localProperties.getProperty("MAP_SDK_API")`.
3. `AndroidManifest.xml` exposes it to the SDK:
   `<meta-data android:name="com.google.android.geo.API_KEY" android:value="${MAPS_API_KEY}"/>`.

> To build on another machine, add `MAP_SDK_API=<key>` to that machine's
> `mobile/android/local.properties`.

**Web** — passed via `--dart-define=MAP_SDK_API=<key>` and read by
`AppConfig.mapSdkApiKey`. At startup `main()` calls `loadMapsSdk(...)`
(`lib/core/location/maps_loader_web.dart`), which injects the Maps JS `<script>`
into the page at runtime. `web/index.html` contains **no key**. Without the
dart-define the map area stays blank.

## Running

Maps render on **Android** and **web** (Chrome/Edge). Windows desktop is not
supported.

### Web (quickest for local testing)

```bash
cd mobile
flutter pub get
export MAP_SDK_API=...          # the key from backend/.env
flutter run -d chrome --dart-define=MAP_SDK_API=$MAP_SDK_API
```

> Substitute a real key. Don't paste a `<placeholder>` — `<` and `>` are shell
> redirection operators, so the value silently arrives empty.

The `--dart-define` is required — the Maps JS SDK is injected at runtime from that
key (nothing is hardcoded in `web/index.html`). The browser will prompt for location;
`geolocator` uses the browser geolocation API (works on `localhost`).

If the map area is blank, open the browser console. `MAP_SDK_API is empty` means the
dart-define never arrived; `Google Maps rejected the MAP_SDK_API key` means the key
was passed but refused (invalid, Maps JavaScript API not enabled, or a referrer
restriction that excludes this origin).

### Android

```bash
flutter run -d <android-device-or-emulator>
```

- Grant location when prompted.
- On an emulator, set a mock position via **Extended Controls → Location** to test
  centering.

Booking flow (either platform): Home → search → the route screen shows pickup/dropoff
markers + line. A tracking screen shows the same for a live delivery.

## What's been done

- Switched the map engine from OpenStreetMap (`flutter_map`) to the Google Maps SDK.
- Added `geolocator` + `LocationService` and centered the map on the current user.
- Blue "my location" dot + recenter button.
- Wired the `MAP_SDK_API` key into the Android build (Gradle → manifest placeholder).
- Preserved pickup/dropoff markers, route polyline, and camera-fit behavior.
- Verified: `flutter analyze` clean; `flutter build apk --debug` succeeds; the key is
  confirmed present in the merged Android manifest.

## Heads-up / known limitations

- **Windows desktop is not supported** by `google_maps_flutter` — the map will not
  render there. Use **web** (`flutter run -d chrome`) or an Android device/emulator.
- **Enable the right APIs / restrict the key.** The key must have **Maps JavaScript
  API** enabled (for web) and **Maps SDK for Android** enabled (for Android) in Google
  Cloud. A grey/blank map area usually means the relevant API is not enabled or the
  key is restricted incorrectly. The key is currently unrestricted and committed to
  `backend/.env` — restrict it by API, by **HTTP referrer** (web) and by Android app
  package (`com.soma.soma`) + debug SHA-1 before shipping.
- **On web the blue "my location" dot may not draw** — `myLocationEnabled` has
  limited support in `google_maps_flutter_web`. Camera centering via `geolocator`
  still works (browser location prompt).
- **Markers use default Google pins** (green pickup / red dropoff). The previous
  custom pin styling wasn't ported; custom bitmap markers are a later polish.
- **The route line is a straight segment** between pickup and dropoff — no real road
  routing yet.

## Next step

Draw the driver and user together on the map (rideshare-style). The plan: feed the
driver's live position from the tracking WebSocket into `SomaMap` as a second marker
and connect it to the user — `SomaMap` is structured to accept this without a rewrite.
