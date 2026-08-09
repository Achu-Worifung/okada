import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/place_tile.dart';
import 'widgets/appearance_selector.dart';
import 'widgets/permission_rows.dart';
import '../../../shared/widgets/soma_bottom_nav.dart';
import '../../auth/domain/auth_entities.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../rider/presentation/rider_intent_controller.dart';
import '../../../core/theme/palette.dart';

/// Account tab — profile summary plus profile, support and account actions.
class AccountScreen extends ConsumerStatefulWidget {
  const AccountScreen({super.key});

  @override
  ConsumerState<AccountScreen> createState() => _AccountScreenState();
}

class _AccountScreenState extends ConsumerState<AccountScreen> {
  bool _busy = false;

  void _showSnack(String message) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
  }

  /// Confirmation dialog. Always resolved (popped) before any network call so
  /// the router's auth redirect never fires underneath an open dialog.
  Future<bool> _confirm({
    required String title,
    required String message,
    required String confirmLabel,
    bool destructive = false,
  }) async {
    final result = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: context.soma.surface,
        title: Text(title, style: context.text.h3),
        content: Text(message, style: context.text.body),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text('Cancel', style: context.text.labelBold.copyWith(color: context.soma.textSecondary)),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(
              confirmLabel,
              style: context.text.labelBold.copyWith(
                color: destructive ? context.soma.danger : context.soma.primary,
              ),
            ),
          ),
        ],
      ),
    );
    return result ?? false;
  }

  Future<void> _switchRole(AppUser user) async {
    if (_busy) return;

    // Becoming a rider goes through the same door as the welcome link: declare
    // the intent and let the router carry them to `/rider/start`.
    //
    // This replaces a confirmation dialog that promised "you'll need to pass
    // verification" without ever saying what that involved — which is exactly
    // what the intro screen shows. A dialog that describes a screen is worse
    // than the screen, and keeping both would leave two rider onboardings to
    // maintain and only one of them tested.
    if (user.role == UserRole.sender) {
      await ref.read(riderIntentProvider.notifier).declare();
      return;
    }

    // Rider → Sender keeps its dialog. It's a mode switch with nothing to
    // explain and nothing to upload, and `RiderHomeScreen` already blocks it
    // outright while a delivery is live.
    final ok = await _confirm(
      title: 'Switch to Sender mode?',
      message: 'You will go back to sending packages.',
      confirmLabel: 'Switch',
    );
    if (!ok || !mounted) return;

    setState(() => _busy = true);
    try {
      await ref
          .read(authControllerProvider.notifier)
          .updateProfile(role: UserRole.sender);
      if (mounted) _showSnack('You are now in Sender mode.');
    } catch (error) {
      if (mounted) _showSnack(asApiException(error).message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _logout() async {
    if (_busy) return;
    final ok = await _confirm(
      title: 'Log out?',
      message: 'You will need to verify your phone number to sign back in.',
      confirmLabel: 'Log out',
    );
    if (!ok || !mounted) return;
    // Clears the session; the router redirect takes over from here.
    await ref.read(authControllerProvider.notifier).logout();
  }

  Future<void> _deleteAccount() async {
    if (_busy) return;
    final ok = await _confirm(
      title: 'Delete account?',
      message: 'This permanently removes your account and delivery history. '
          'This cannot be undone.',
      confirmLabel: 'Delete',
      destructive: true,
    );
    if (!ok || !mounted) return;

    setState(() => _busy = true);
    try {
      await ref.read(authControllerProvider.notifier).deleteAccount();
    } catch (error) {
      if (mounted) _showSnack(asApiException(error).message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = ref.watch(authControllerProvider).user;
    // Momentarily null after logout/delete, before the router redirects away.
    if (user == null) return const Scaffold(body: SizedBox.shrink());

    final isRider = user.role == UserRole.rider;
    final roleLabel = isRider ? 'Rider' : 'Sender';

    return Scaffold(
      bottomNavigationBar: SomaBottomNav(
        currentIndex: 2,
        onTap: (index) {
          if (index == 0) context.go('/home');
          if (index == 1) context.go('/activity');
        },
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(26, 6, 26, 26),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const SizedBox(height: 10),
                Text('Account', style: context.text.h1),
                const SizedBox(height: 24),
                Center(
                  child: Column(
                    children: [
                      CircleAvatar(
                        radius: 34,
                        backgroundColor: context.soma.primary,
                        child: Text(
                          user.displayInitial,
                          style: context.text.h2
                              .copyWith(color: context.soma.onPrimary),
                        ),
                      ),
                      const SizedBox(height: 12),
                      Text(user.name ?? 'Add your name', style: context.text.h2),
                      const SizedBox(height: 4),
                      Text(user.phone, style: context.text.body),
                      const SizedBox(height: 10),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
                        decoration: BoxDecoration(
                          color: context.soma.primaryTint,
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: context.soma.primaryTintBorder),
                        ),
                        child: Text(
                          roleLabel,
                          style: context.text.labelBold.copyWith(color: context.soma.primaryTextOnTint),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 28),
                const _SectionLabel('Profile'),
                PlaceTile(
                  title: 'Edit profile',
                  subtitle: 'Update your name',
                  icon: Icons.edit_outlined,
                  onTap: () => context.push('/account/edit'),
                ),
                PlaceTile(
                  title: 'Payment methods',
                  subtitle: 'Mobile Money accounts',
                  icon: Icons.account_balance_wallet_outlined,
                  onTap: () => context.push('/account/payment-methods'),
                ),
                PlaceTile(
                  title: 'Switch to ${isRider ? 'Sender' : 'Rider'} mode',
                  subtitle: 'Currently: $roleLabel',
                  icon: Icons.swap_horiz,
                  onTap: () => _switchRole(user),
                ),
                const SizedBox(height: 18),
                // Above Appearance, because these two decide whether the app
                // can do its job and Appearance decides how it looks.
                const _SectionLabel('Permissions'),
                const PermissionRows(),
                const SizedBox(height: 18),
                const _SectionLabel('Appearance'),
                const AppearanceSelector(),
                const SizedBox(height: 18),
                const _SectionLabel('Support'),
                PlaceTile(
                  title: 'Help & Support',
                  subtitle: 'Get help with a delivery',
                  icon: Icons.help_outline,
                  onTap: () => context.push('/account/help'),
                ),
                PlaceTile(
                  title: 'Terms of Service',
                  subtitle: 'How OkadaDrop works',
                  icon: Icons.description_outlined,
                  onTap: () => context.push('/legal/terms'),
                ),
                PlaceTile(
                  title: 'Privacy Policy',
                  subtitle: 'How we handle your data',
                  icon: Icons.lock_outline,
                  onTap: () => context.push('/legal/privacy'),
                ),
                const SizedBox(height: 18),
                const _SectionLabel('Account'),
                PlaceTile(
                  title: 'Log out',
                  subtitle: 'Sign out of this device',
                  icon: Icons.logout,
                  onTap: _logout,
                ),
                _DangerTile(
                  title: 'Delete account',
                  subtitle: 'Permanently remove your account and data',
                  icon: Icons.delete_outline,
                  busy: _busy,
                  onTap: _deleteAccount,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _SectionLabel extends StatelessWidget {
  const _SectionLabel(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(left: 4, bottom: 4),
      child: Text(text, style: context.text.caption),
    );
  }
}

/// A [PlaceTile]-shaped row tinted red for the destructive delete action.
class _DangerTile extends StatelessWidget {
  const _DangerTile({
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.onTap,
    this.busy = false,
  });

  final String title;
  final String subtitle;
  final IconData icon;
  final VoidCallback onTap;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    final red = context.soma.danger;
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 4),
        child: Row(
          children: [
            Container(
              width: 38,
              height: 38,
              decoration: BoxDecoration(
                color: context.soma.dangerTint,
                shape: BoxShape.circle,
              ),
              child: busy
                  ? Padding(
                      padding: const EdgeInsets.all(9),
                      child: CircularProgressIndicator(strokeWidth: 2, color: red),
                    )
                  : Icon(icon, size: 18, color: red),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.text.label.copyWith(color: red),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    subtitle,
                    maxLines: 1,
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
