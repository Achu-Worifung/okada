import 'package:flutter/material.dart';

import '../../core/theme/spacing.dart';
import '../../core/theme/typography.dart';
import '../../core/theme/palette.dart';

/// The empty and failed states a loaded list can land in.
///
/// Both are the same object — glyph, one line of what happened, one line of
/// what to do, and an action — so they live together and can't drift apart.
/// The shop had five hand-written variants of this between them: three that
/// were a single sentence with no way forward ("No orders yet."), and two that
/// dropped the user in a dead end with no retry after a transient 500.
///
/// Each fills its parent through a scrollable, so dropping one inside a
/// [RefreshIndicator] still gives the user something to pull on. An error
/// state you can't refresh is how a five-second outage becomes an
/// uninstall.
class _StateView extends StatelessWidget {
  const _StateView({
    required this.icon,
    required this.iconColor,
    required this.title,
    this.body,
    this.action,
  });

  final IconData icon;
  final Color iconColor;
  final String title;
  final String? body;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) => SingleChildScrollView(
        physics: const AlwaysScrollableScrollPhysics(),
        child: ConstrainedBox(
          constraints: BoxConstraints(minHeight: constraints.maxHeight),
          child: Center(
            child: Padding(
              padding: EdgeInsets.symmetric(
                horizontal: somaGutter(context),
                vertical: SomaSpacing.xxl,
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(icon, size: 44, color: iconColor),
                  const SizedBox(height: SomaSpacing.md),
                  Text(
                    title,
                    style: context.text.titleM,
                    textAlign: TextAlign.center,
                  ),
                  if (body != null) ...[
                    const SizedBox(height: SomaSpacing.xs),
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 300),
                      child: Text(
                        body!,
                        style: context.text.caption,
                        textAlign: TextAlign.center,
                      ),
                    ),
                  ],
                  if (action != null) ...[
                    const SizedBox(height: SomaSpacing.lg),
                    action!,
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Nothing here yet — and what to do about it.
///
/// An empty state is the first screen a new user sees of a feature, so it
/// carries the teaching the feature never got to do. Say what will appear
/// here, and give them the one action that fills it.
class EmptyState extends StatelessWidget {
  const EmptyState({
    super.key,
    required this.icon,
    required this.title,
    this.body,
    this.actionLabel,
    this.onAction,
  });

  final IconData icon;
  final String title;
  final String? body;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) => _StateView(
        icon: icon,
        iconColor: context.soma.textMuted,
        title: title,
        body: body,
        action: actionLabel == null || onAction == null
            ? null
            : _ActionLink(label: actionLabel!, onTap: onAction!),
      );
}

/// It failed, and here is the way back.
///
/// Always carries the retry: the message alone tells the user the app is
/// broken, the button tells them it might not be.
class ErrorRetry extends StatelessWidget {
  const ErrorRetry({
    super.key,
    required this.message,
    required this.onRetry,
    this.title = "That didn't load",
  });

  final String title;
  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => _StateView(
        icon: Icons.cloud_off_rounded,
        iconColor: context.soma.textMuted,
        title: title,
        body: message.isEmpty
            ? 'Check your connection and try again.'
            : message,
        action: _ActionLink(label: 'Try again', onTap: onRetry),
      );
}

/// A text button at the shared 48 dp target, rather than whatever height the
/// label happens to make it.
class _ActionLink extends StatelessWidget {
  const _ActionLink({required this.label, required this.onTap});

  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => TextButton(
        onPressed: onTap,
        style: TextButton.styleFrom(
          minimumSize: const Size(88, 48),
          foregroundColor: context.soma.primary,
        ),
        child: Text(
          label,
          style: context.text.labelBold.copyWith(color: context.soma.primary),
        ),
      );
}
