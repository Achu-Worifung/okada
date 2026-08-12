import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../core/theme/palette.dart';

/// The rounded-square back chevron used at the top of secondary screens.
class SomaBackButton extends StatelessWidget {
  const SomaBackButton({super.key, this.onTap, this.fallbackRoute = '/home'});

  final VoidCallback? onTap;

  /// Where to go when there is nothing to pop — e.g. a screen reached via
  /// `context.go` (a deep link, or a post-checkout replace) sits at the root of
  /// the stack, so `pop` would be a no-op and the chevron would look dead.
  final String fallbackRoute;

  void _back(BuildContext context) {
    // go_router's own pop, not Navigator.maybePop: the two disagree about the
    // stack when routes are pushed/replaced through go_router, which is what
    // made this button silently do nothing on some screens.
    if (context.canPop()) {
      context.pop();
    } else {
      context.go(fallbackRoute);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: 'Back',
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap ?? () => _back(context),
        child: Container(
          width: 44,
          height: 44,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: context.soma.border, width: 1.5),
          ),
          child: Icon(Icons.chevron_left, color: context.soma.ink, size: 24),
        ),
      ),
    );
  }
}
