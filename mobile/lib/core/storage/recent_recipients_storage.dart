import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Someone the user has sent a package to before.
class RecentRecipient {
  const RecentRecipient({required this.name, required this.phone});

  final String name;

  /// E.164, e.g. "+233209876543".
  final String phone;

  /// First name only — chip-sized label for the quick-fill row.
  String get shortLabel => name.trim().split(RegExp(r'\s+')).first;

  factory RecentRecipient.fromJson(Map<String, dynamic> json) =>
      RecentRecipient(
        name: json['name'] as String,
        phone: json['phone'] as String,
      );

  Map<String, dynamic> toJson() => {'name': name, 'phone': phone};
}

/// Remembers the last few recipients so repeat bookings — the core habit of a
/// courier app — fill the recipient in one tap instead of retyping.
class RecentRecipientsStorage {
  RecentRecipientsStorage([FlutterSecureStorage? storage])
      : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'soma_recent_recipients';
  static const _max = 4;
  final FlutterSecureStorage _storage;

  Future<List<RecentRecipient>> load() async {
    try {
      final raw = await _storage.read(key: _key);
      if (raw == null) return const [];
      return [
        for (final e in jsonDecode(raw) as List)
          RecentRecipient.fromJson(e as Map<String, dynamic>),
      ];
    } catch (_) {
      return const []; // corrupt/legacy payloads just mean no suggestions
    }
  }

  /// Records [recipients] as the most recent, deduplicating by phone and
  /// keeping at most [_max].
  Future<void> remember(List<RecentRecipient> recipients) async {
    final existing = await load();
    final merged = <RecentRecipient>[
      ...recipients,
      ...existing.where(
        (e) => recipients.every((r) => r.phone != e.phone),
      ),
    ];
    await _storage.write(
      key: _key,
      value: jsonEncode([
        for (final r in merged.take(_max)) r.toJson(),
      ]),
    );
  }
}
