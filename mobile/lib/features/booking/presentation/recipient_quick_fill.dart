import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter_native_contact_picker/flutter_native_contact_picker.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
import '../../../core/storage/recent_recipients_storage.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/utils/gh_phone.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../../core/theme/palette.dart';

/// One-tap shortcuts for the recipient fields: pick from the phone's contacts,
/// use the sender's own details ("Me"), or reuse a recent recipient. Each fills
/// the form via [onFill] with the name and the local phone digits (no +233).
class RecipientQuickFill extends ConsumerStatefulWidget {
  const RecipientQuickFill({
    super.key,
    required this.onFill,
    this.includeMe = true,
  });

  final void Function(String name, String localPhoneDigits) onFill;
  final bool includeMe;

  @override
  ConsumerState<RecipientQuickFill> createState() => _RecipientQuickFillState();
}

class _RecipientQuickFillState extends ConsumerState<RecipientQuickFill> {
  List<RecentRecipient> _recents = const [];

  @override
  void initState() {
    super.initState();
    ref.read(recentRecipientsStorageProvider).load().then((recents) {
      if (mounted) setState(() => _recents = recents);
    });
  }

  Future<void> _pickFromContacts() async {
    try {
      final contact = await FlutterNativeContactPicker().selectPhoneNumber();
      final phone =
          contact?.selectedPhoneNumber ?? contact?.phoneNumbers?.firstOrNull;
      if (contact == null || phone == null) return;
      widget.onFill(contact.fullName ?? '', ghPhoneLocalDigits(phone));
    } catch (_) {
      // Picker unavailable (e.g. web) or dismissed — the form still works.
    }
  }

  @override
  Widget build(BuildContext context) {
    final me = widget.includeMe ? ref.watch(authControllerProvider).user : null;
    final meName = me?.name?.trim();

    final chips = <Widget>[
      if (!kIsWeb)
        _QuickChip(
          icon: Icons.person_search_outlined,
          label: 'From contacts',
          onTap: _pickFromContacts,
        ),
      if (me != null && meName != null && meName.isNotEmpty)
        _QuickChip(
          icon: Icons.account_circle_outlined,
          label: 'Me',
          onTap: () => widget.onFill(meName, ghPhoneLocalDigits(me.phone)),
        ),
      for (final r in _recents)
        _QuickChip(
          icon: Icons.history,
          label: r.shortLabel,
          onTap: () => widget.onFill(r.name, ghPhoneLocalDigits(r.phone)),
        ),
    ];
    if (chips.isEmpty) return const SizedBox.shrink();

    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: [
          for (var i = 0; i < chips.length; i++) ...[
            chips[i],
            if (i != chips.length - 1) const SizedBox(width: 8),
          ],
        ],
      ),
    );
  }
}

class _QuickChip extends StatelessWidget {
  const _QuickChip({
    required this.icon,
    required this.label,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(20),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 8),
        decoration: BoxDecoration(
          color: context.soma.surface,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: context.soma.border, width: 1.5),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 16, color: context.soma.primary),
            const SizedBox(width: 6),
            Text(
              label,
              style: context.text.caption.copyWith(
                color: context.soma.ink,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
