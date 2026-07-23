import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
import '../data/inbox_api.dart';
import '../domain/app_notification.dart';

final inboxApiProvider =
    Provider<InboxApi>((ref) => InboxApi(ref.read(dioProvider)));

/// The cached inbox behind the bell. Refreshed ("polled") by invalidating:
/// when Home mounts, when a foreground push arrives, and after the inbox
/// screen marks everything read.
final inboxProvider =
    FutureProvider<Inbox>((ref) => ref.read(inboxApiProvider).fetch());

/// The badge count. Zero while loading or on error — a broken badge must
/// never block the home screen.
final unreadCountProvider = Provider<int>(
  (ref) => ref.watch(inboxProvider).maybeWhen(
        data: (inbox) => inbox.unread,
        orElse: () => 0,
      ),
);
