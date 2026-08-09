import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:permission_handler/permission_handler.dart';

import '../../../../core/permissions/app_permissions.dart';
import '../../../../core/providers/providers.dart';
import '../../../../core/theme/palette.dart';
import '../../../../core/theme/typography.dart';

/// The Permissions block in Account: location and notifications, each showing
/// what it is right now and offering the only control that can change it.
///
/// This exists because declining during onboarding used to be permanent. The
/// primer runs once per device and never returns, and nothing else in the app
/// mentioned either permission — so "Not now" quietly meant "never", and a
/// sender who had turned notifications down had no way back to the app's whole
/// point: being told where their package is while the app is closed.
///
/// The rows re-read their status on resume, because the change happens in the
/// system settings app and the OS does not tell us when the user comes back.
class PermissionRows extends ConsumerStatefulWidget {
  const PermissionRows({super.key});

  @override
  ConsumerState<PermissionRows> createState() => _PermissionRowsState();
}

class _PermissionRowsState extends ConsumerState<PermissionRows>
    with WidgetsBindingObserver {
  static const _entries = <_PermissionEntry>[
    _PermissionEntry(
      permission: Permission.notification,
      title: 'Notifications',
      icon: Icons.notifications_none,
      onCopy: 'Delivery updates are on',
      offCopy: 'Turn on to hear when your package moves',
    ),
    _PermissionEntry(
      permission: Permission.location,
      title: 'Location',
      icon: Icons.my_location,
      onCopy: 'Used to set your pickup point',
      offCopy: 'Turn on to skip typing your pickup address',
    ),
  ];

  final _states = <Permission, PermissionState>{};

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _refresh();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _refresh();
  }

  Future<void> _refresh() async {
    final permissions = ref.read(appPermissionsProvider);
    final resolved = <Permission, PermissionState>{};
    for (final entry in _entries) {
      resolved[entry.permission] = await permissions.status(entry.permission);
    }
    if (!mounted) return;
    setState(() => _states
      ..clear()
      ..addAll(resolved));
  }

  Future<void> _act(_PermissionEntry entry) async {
    final permissions = ref.read(appPermissionsProvider);
    final current = _states[entry.permission];

    // Granted rows still lead to settings — that is where you go to switch one
    // back off, and a row you cannot tap looks broken next to one you can.
    if (current == PermissionState.granted ||
        current == PermissionState.blocked) {
      await permissions.openSettings();
      return;
    }

    final result = await permissions.request(entry.permission);
    if (!mounted) return;
    setState(() => _states[entry.permission] = result);

    // A fresh notification grant is the moment this device becomes reachable.
    if (result == PermissionState.granted &&
        entry.permission == Permission.notification) {
      unawaited(ref.read(pushServiceProvider).syncToken());
    }

    // Blocked can't be fixed in-app; hand straight over rather than making the
    // user tap a row that just did nothing.
    if (result == PermissionState.blocked) await permissions.openSettings();
  }

  @override
  Widget build(BuildContext context) {
    final visible = _entries
        .where((e) => _states[e.permission] != PermissionState.unavailable)
        .toList();
    if (visible.isEmpty) return const SizedBox.shrink();

    return Column(
      children: [
        for (final entry in visible)
          _PermissionRow(
            entry: entry,
            state: _states[entry.permission],
            onTap: () => _act(entry),
          ),
      ],
    );
  }
}

class _PermissionEntry {
  const _PermissionEntry({
    required this.permission,
    required this.title,
    required this.icon,
    required this.onCopy,
    required this.offCopy,
  });

  final Permission permission;
  final String title;
  final IconData icon;
  final String onCopy;
  final String offCopy;
}

/// A [PlaceTile]-shaped row carrying a state. Deliberately the same geometry as
/// every other Account row — 38px chip, label over caption — so the section
/// reads as part of the list rather than as a control panel bolted on.
class _PermissionRow extends StatelessWidget {
  const _PermissionRow({
    required this.entry,
    required this.state,
    required this.onTap,
  });

  final _PermissionEntry entry;
  final PermissionState? state;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final on = state == PermissionState.granted;
    // Signal Green means live/active, and a permission we hold is exactly that.
    // Everything else stays neutral — an off permission is a choice, not an
    // error, so it never goes red.
    final chipBg = on ? context.soma.primaryTint : context.soma.bgSoft;
    final chipFg = on ? context.soma.primary : context.soma.textSlate;

    return Semantics(
      button: true,
      // State is spoken, not just drawn: "On"/"Off" is a coloured chip and a
      // word on screen, and both reach a screen reader through this label.
      label: '${entry.title}, ${on ? 'on' : 'off'}',
      excludeSemantics: true,
      child: InkWell(
        onTap: state == null ? null : onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 4),
          child: Row(
            children: [
              Container(
                width: 38,
                height: 38,
                decoration: BoxDecoration(color: chipBg, shape: BoxShape.circle),
                child: Icon(entry.icon, size: 18, color: chipFg),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      entry.title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: context.text.label,
                    ),
                    const SizedBox(height: 2),
                    Text(
                      on ? entry.onCopy : entry.offCopy,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: context.text.caption,
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 12),
              _StatePill(on: on, pending: state == null),
            ],
          ),
        ),
      ),
    );
  }
}

/// On / Off, in words. Never colour alone — the pill carries a label, and the
/// row's caption says the same thing a second way.
class _StatePill extends StatelessWidget {
  const _StatePill({required this.on, required this.pending});

  final bool on;
  final bool pending;

  @override
  Widget build(BuildContext context) {
    if (pending) return const SizedBox(width: 44, height: 26);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: on ? context.soma.primaryTint : context.soma.bgSoft,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(
          color: on ? context.soma.primaryTintBorder : context.soma.border,
        ),
      ),
      child: Text(
        on ? 'On' : 'Off',
        style: context.text.small.copyWith(
          color: on ? context.soma.primaryTextOnTint : context.soma.textSlate,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}
