import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../../features/shop/domain/cart_draft.dart';

/// Keeps the in-progress cart across app restarts.
///
/// The cart lived only in a Riverpod notifier, which means Android reclaiming
/// the process during a phone call took eight items with it — on a connection
/// the user pays for by the megabyte, and having already spent that money once
/// to load the catalog. `CartDraft` was already immutable with a serializer for
/// the order body, so this is the cheap half of the fix.
///
/// Prices are snapshotted with the line, and a stale price is a real risk after
/// a long gap, but it is not this layer's problem to solve: the server prices
/// the order at checkout, and the quote step is where a changed price surfaces.
/// What matters here is that the user's *choices* survive.
class CartStorage {
  CartStorage([FlutterSecureStorage? storage])
      : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'soma_cart_draft';
  final FlutterSecureStorage _storage;

  Future<CartDraft> load() async {
    try {
      final raw = await _storage.read(key: _key);
      if (raw == null) return const CartDraft();
      return CartDraft.fromJson(jsonDecode(raw) as Map<String, dynamic>);
    } catch (_) {
      // A corrupt or legacy payload means an empty cart, never a crash on
      // launch. The shop is not important enough to break the app over.
      return const CartDraft();
    }
  }

  /// Writes [draft], or clears the record when the cart is empty so a stale
  /// cart can't outlive the order it became.
  Future<void> save(CartDraft draft) async {
    try {
      if (draft.isEmpty) {
        await _storage.delete(key: _key);
      } else {
        await _storage.write(key: _key, value: jsonEncode(draft.toJson()));
      }
    } catch (_) {
      // Persistence is an enhancement; a failed write must never take down the
      // tap that triggered it.
    }
  }
}
