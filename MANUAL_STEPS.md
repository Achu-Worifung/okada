# Manual Steps — Owner To-Do

Things that only **you** can do: anything needing a real account, a secret, a
paid API key, or access to the Firebase/Play/App Store consoles. Claude can't
(and shouldn't) handle these, so they get parked here with enough context to act
on later.

**How this file works**
- Claude appends an item here whenever it finishes code that depends on a step
  only you can complete.
- Each item says *what*, *why it matters*, and the *exact steps*.
- Tick the box when done: `- [ ]` → `- [x]`. Leave a dated note if useful.

---

## Push notifications (Firebase Cloud Messaging)

The in-app alerts (rider offer sheet + buzz, sender "Rider found" banner) work
today over the WebSocket with no setup. The steps below are only needed for
**pushes that reach a backgrounded or closed app** — the backend and client code
for those are already written and dormant until the credentials exist.

- [ ] **Backend: add the FCM service-account file.**
  - Why: `build_notifier()` returns a no-op notifier while `FCM_CREDENTIALS_FILE`
    is unset, so `notify_offer` / `notify_status` never actually send.
  - Steps:
    1. Firebase Console → your project → Project Settings → Service accounts →
       **Generate new private key**. Downloads a JSON file.
    2. Put it somewhere the backend can read (do **not** commit it — it's a
       secret).
    3. Set `FCM_CREDENTIALS_FILE=/abs/path/to/service-account.json` in the
       backend env (see `backend/.env.example:35`).
    4. Restart the API + Celery workers. On the next dispatch/accept you should
       see FCM sends instead of the no-op path.

- [ ] **Mobile: add the Firebase app config so devices can receive a token.**
  - Why: the client already calls `syncToken()` and handles taps, but a device
    only gets an FCM token if the app is registered with a Firebase project.
  - Steps:
    1. Firebase Console → add an **Android** app (package name from
       `mobile/android/app/build.gradle`) and an **iOS** app (bundle id).
    2. Drop `google-services.json` into `mobile/android/app/` and
       `GoogleService-Info.plist` into `mobile/ios/Runner/` (both are
       gitignored / secret-ish — keep them out of public history).
    3. iOS only: enable Push Notifications + Background Modes capabilities in
       Xcode, and upload an APNs auth key in Firebase.
    4. Rebuild the app. Tapping a delivered notification should now open the
       right screen (sender → tracking, rider → rider home).

---

## Third-party credentials for going live

The backend ships with `PROVIDERS_LIVE=false`, which uses built-in dev fakes
(OTP `000000`, canned places, deterministic distances) so everything runs with
no external keys. Flipping to real services needs the accounts below. All live
in the backend env — template at `backend/.env.example`.

- [ ] **Google Maps Platform** — Places Autocomplete, Distance Matrix, Geocoding,
  Directions.
  - Backend: `GOOGLE_MAPS_API_KEY` (`.env.example:49`).
  - Mobile: the map SDK key is passed separately as `MAP_SDK_API`
    (`--dart-define=MAP_SDK_API=<key>` for web; set natively for Android/iOS —
    see `mobile/lib/core/config/app_config.dart:24`).
  - Note: the GPS re-routing feature calls the backend `/places/route`, so a
    Directions-enabled key makes those road routes real instead of straight
    lines.

- [ ] **Twilio Verify** — SMS one-time passcodes.
  - `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_VERIFY_SERVICE_SID`
    (`.env.example:44-46`).

- [ ] **Paystack** — payments.
  - `PAYSTACK_SECRET_KEY` (`.env.example:53`).

- [ ] **Set `PROVIDERS_LIVE=true`** once the three above are filled
  (`.env.example:41`). Leave it `false` for local dev to keep using the fakes.

---

## Production hardening

- [ ] **Rotate `JWT_SECRET`.** The template ships `change-me-in-production-please`
  (`.env.example:10`). Set a strong random value in any real environment — it
  signs auth tokens.
- [ ] **Lock down `CORS_ORIGINS`** to your real web origins before production
  (`.env.example:7`).
