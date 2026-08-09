import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';

/// Whether someone is partway into becoming a rider.
///
/// Three values, and the third one matters: `true` (they've said they want to
/// ride and haven't started verification yet), `false` (they haven't), and
/// **null — not yet read from storage**. The router's `redirect` is
/// synchronous, so without the null it would have to guess during the first
/// frames after launch, send a resuming rider to `/home`, and then yank them
/// to `/rider/start` when the read landed. The router holds at the splash
/// while this is null, exactly as it already does for
/// [AuthState.initializing].
class RiderIntentController extends Notifier<bool?> {
  @override
  bool? build() {
    _hydrate();
    return null;
  }

  Future<void> _hydrate() async {
    final pending = await ref.read(riderIntentStorageProvider).isPending();
    // A declare()/clear() can beat the read home on a slow secure-storage
    // call; don't let a stale value overwrite a decision already made.
    state ??= pending;
  }

  /// Records the intent. The router redirect reacts to this — it does not need
  /// (and must not be given) a navigation call alongside it: a pushed route
  /// would be popped by the redirect chain, whereas a redirect-computed
  /// destination survives it. This is why both doors into the flow — the
  /// welcome link and Account → Switch role — are one line each.
  Future<void> declare() async {
    state = true;
    await ref.read(riderIntentStorageProvider).markPending();
  }

  /// Spends the intent: on "Start verification", and on every way out
  /// ("Not now", System Back, or choosing Get started instead).
  Future<void> clear() async {
    state = false;
    await ref.read(riderIntentStorageProvider).clear();
  }
}

final riderIntentProvider =
    NotifierProvider<RiderIntentController, bool?>(RiderIntentController.new);
