import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:permission_handler/permission_handler.dart';

import '../../../../core/permissions/app_permissions.dart';
import '../../../../core/providers/providers.dart';
import '../../../../core/theme/palette.dart';
import '../../../../core/theme/spacing.dart';
import '../../../../core/theme/typography.dart';

/// A single, dismissible offer to switch notifications on, shown inside the
/// live status sheet while a delivery is actually moving.
///
/// This is the in-context ask the onboarding primer can only approximate. On
/// the primer the benefit is hypothetical; here there is a real package on a
/// real bike and the sender is staring at the screen precisely because they
/// want to know when it moves. If they say no here, they have said no with full
/// information — so it is asked once, remembered, and never raised again.
///
/// Deliberately not a dialog. Interrupting a live tracking screen with a modal
/// to ask for a convenience would be the app talking over the thing the user
/// came for.
class PushNudge extends ConsumerStatefulWidget {
  const PushNudge({super.key});

  @override
  ConsumerState<PushNudge> createState() => _PushNudgeState();
}

class _PushNudgeState extends ConsumerState<PushNudge> {
  bool _visible = false;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _resolve();
  }

  Future<void> _resolve() async {
    final dismissed = await ref.read(nudgeStorageProvider).pushNudgeDismissed();
    if (dismissed || !mounted) return;
    final state = await ref
        .read(appPermissionsProvider)
        .status(Permission.notification);
    if (!mounted) return;
    // Only worth raising where tapping it can still open a dialog. Blocked
    // needs the settings app, and sending someone out of a live tracking screen
    // into system settings is a worse trade than staying quiet — the Account
    // rows carry that path for whenever they're ready.
    setState(() => _visible = state == PermissionState.denied);
  }

  Future<void> _enable() async {
    if (_busy) return;
    setState(() => _busy = true);
    final result = await ref
        .read(appPermissionsProvider)
        .request(Permission.notification);
    if (!mounted) return;
    setState(() => _busy = false);

    if (result == PermissionState.granted) {
      unawaited(ref.read(pushServiceProvider).syncToken());
      setState(() => _visible = false);
      return;
    }
    // Asked and refused a second time. That is an answer; stop asking.
    await _dismiss();
  }

  Future<void> _dismiss() async {
    await ref.read(nudgeStorageProvider).dismissPushNudge();
    if (mounted) setState(() => _visible = false);
  }

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.disableAnimationsOf(context);
    return AnimatedSize(
      duration: Duration(milliseconds: reduceMotion ? 0 : 220),
      curve: const Cubic(0.25, 1, 0.5, 1),
      alignment: Alignment.topCenter,
      child: !_visible
          ? const SizedBox(width: double.infinity)
          : Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Container(
                padding: const EdgeInsets.fromLTRB(14, 12, 8, 12),
                decoration: BoxDecoration(
                  color: context.soma.bgSofter,
                  borderRadius:
                      BorderRadius.circular(SomaSpacing.radiusField),
                  border: Border.all(color: context.soma.border),
                ),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Get told when this moves',
                            style: context.text.label,
                          ),
                          const SizedBox(height: 2),
                          Text(
                            'Turn on notifications and you can close the app.',
                            style: context.text.caption,
                          ),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              _NudgeAction(
                                label: 'Turn on',
                                busy: _busy,
                                emphasis: true,
                                onTap: _enable,
                              ),
                              const SizedBox(width: 4),
                              _NudgeAction(
                                label: 'No thanks',
                                onTap: _dismiss,
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
    );
  }
}

/// A text action sized to a 48dp tap target without looking like a button —
/// the nudge is an offer inside a sheet, not a second primary action competing
/// with the delivery it's attached to.
class _NudgeAction extends StatelessWidget {
  const _NudgeAction({
    required this.label,
    required this.onTap,
    this.emphasis = false,
    this.busy = false,
  });

  final String label;
  final VoidCallback onTap;
  final bool emphasis;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    return TextButton(
      onPressed: busy ? null : onTap,
      style: TextButton.styleFrom(
        minimumSize: const Size(48, 44),
        padding: const EdgeInsets.symmetric(horizontal: 12),
        tapTargetSize: MaterialTapTargetSize.padded,
      ),
      child: busy
          ? SizedBox(
              height: 16,
              width: 16,
              child: CircularProgressIndicator(
                strokeWidth: 2,
                color: context.soma.primary,
              ),
            )
          : Text(
              label,
              style: context.text.labelBold.copyWith(
                color: emphasis
                    ? context.soma.primary
                    : context.soma.textSecondary,
              ),
            ),
    );
  }
}
