import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/typography.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../domain/app_notification.dart';
import 'notifications_controller.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/skeleton.dart';

/// The inbox behind the Home bell: every offer and delivery update, newest
/// first. Opening it marks everything read (which clears the badge), but this
/// screen keeps its own snapshot so the unread highlights stay visible while
/// you look at them.
class NotificationsScreen extends ConsumerStatefulWidget {
  const NotificationsScreen({super.key});

  @override
  ConsumerState<NotificationsScreen> createState() =>
      _NotificationsScreenState();
}

class _NotificationsScreenState extends ConsumerState<NotificationsScreen> {
  List<AppNotification>? _items;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _failed = false);
    try {
      final api = ref.read(inboxApiProvider);
      final inbox = await api.fetch();
      if (!mounted) return;
      setState(() => _items = inbox.items);
      if (inbox.unread > 0) {
        // Best-effort: the badge clears via the shared provider either way.
        await api.markAllRead().catchError((_) {});
        ref.invalidate(inboxProvider);
      }
    } catch (_) {
      if (mounted) setState(() => _failed = true);
    }
  }

  void _openTarget(AppNotification n) {
    if (n.type == 'offer') {
      context.push('/rider');
    } else if (n.deliveryId != null) {
      context.push('/track/${n.deliveryId}');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 6, 22, 0),
              child: Row(
                children: [
                  const SomaBackButton(),
                  const SizedBox(width: 14),
                  Text('Notifications', style: context.text.h3),
                ],
              ),
            ),
            Expanded(child: _buildBody()),
          ],
        ),
      ),
    );
  }

  Widget _buildBody() {
    if (_failed) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text("Couldn't load notifications.", style: context.text.body),
            const SizedBox(height: 10),
            TextButton(
              onPressed: _load,
              child: Text(
                'Try again',
                style: context.text.labelBold.copyWith(color: context.soma.primary),
              ),
            ),
          ],
        ),
      );
    }
    final items = _items;
    if (items == null) {
      return const SkeletonRows(count: 7);
    }
    if (items.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.notifications_none,
              size: 44,
              color: context.soma.textMuted,
            ),
            const SizedBox(height: 12),
            Text('Nothing yet', style: context.text.h3),
            const SizedBox(height: 6),
            Text(
              "Delivery updates and offers will land here.",
              style: context.text.caption,
            ),
          ],
        ),
      );
    }
    return RefreshIndicator(
      color: context.soma.primary,
      onRefresh: _load,
      child: ListView.separated(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(22, 14, 22, 24),
        itemCount: items.length,
        separatorBuilder: (_, __) =>
            Divider(height: 1, color: context.soma.divider),
        itemBuilder: (_, i) => _NotificationTile(
          notification: items[i],
          onTap: () => _openTarget(items[i]),
        ),
      ),
    );
  }
}

class _NotificationTile extends StatelessWidget {
  const _NotificationTile({required this.notification, required this.onTap});

  final AppNotification notification;
  final VoidCallback onTap;

  static String _timeAgo(DateTime? time) {
    if (time == null) return '';
    final diff = DateTime.now().difference(time);
    if (diff.inMinutes < 1) return 'Just now';
    if (diff.inHours < 1) return '${diff.inMinutes}m ago';
    if (diff.inDays < 1) return '${diff.inHours}h ago';
    if (diff.inDays < 7) return '${diff.inDays}d ago';
    return '${time.day}/${time.month}/${time.year}';
  }

  @override
  Widget build(BuildContext context) {
    final unread = !notification.read;
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 4),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 38,
              height: 38,
              decoration: BoxDecoration(
                color: unread ? context.soma.primaryTint : context.soma.bgSofter,
                shape: BoxShape.circle,
              ),
              child: Icon(
                notification.type == 'offer'
                    ? Icons.two_wheeler
                    : Icons.inventory_2_outlined,
                size: 18,
                color: unread ? context.soma.primary : context.soma.textSecondary,
              ),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          notification.title,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: unread ? context.text.labelBold : context.text.label,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Text(_timeAgo(notification.createdAt),
                          style: context.text.small),
                      if (unread) ...[
                        const SizedBox(width: 6),
                        Container(
                          width: 8,
                          height: 8,
                          decoration: BoxDecoration(
                            color: context.soma.primary,
                            shape: BoxShape.circle,
                          ),
                        ),
                      ],
                    ],
                  ),
                  const SizedBox(height: 2),
                  Text(
                    notification.body,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.caption,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
