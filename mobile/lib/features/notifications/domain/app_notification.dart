/// One entry in the user's notification inbox (the bell).
class AppNotification {
  const AppNotification({
    required this.id,
    required this.type,
    required this.title,
    required this.body,
    required this.read,
    this.deliveryId,
    this.createdAt,
  });

  final String id;

  /// 'offer' (rider-facing) or 'status' (sender-facing).
  final String type;
  final String title;
  final String body;
  final bool read;
  final String? deliveryId;
  final DateTime? createdAt;

  factory AppNotification.fromJson(Map<String, dynamic> json) =>
      AppNotification(
        id: json['id'] as String,
        type: json['type'] as String,
        title: json['title'] as String,
        body: json['body'] as String,
        read: json['read'] as bool,
        deliveryId: json['delivery_id'] as String?,
        createdAt: json['created_at'] != null
            ? DateTime.tryParse(json['created_at'] as String)?.toLocal()
            : null,
      );
}

/// The bell's payload: latest notifications plus the badge count.
class Inbox {
  const Inbox({required this.items, required this.unread});

  final List<AppNotification> items;
  final int unread;

  factory Inbox.fromJson(Map<String, dynamic> json) => Inbox(
        items: (json['items'] as List? ?? [])
            .map((e) => AppNotification.fromJson(e as Map<String, dynamic>))
            .toList(),
        unread: (json['unread'] as num).toInt(),
      );
}
