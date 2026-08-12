import 'package:flutter/material.dart';

import '../../core/theme/spacing.dart';
import '../../core/theme/typography.dart';
import '../../core/theme/palette.dart';

/// A persistent failure banner for high-stakes moments.
///
/// The rule this encodes: a failure the user *paid for* — a payment, an order,
/// a cancellation — never goes in a snackbar. A snackbar is a message you can
/// miss by looking away, and "did my money go?" is not a question the app is
/// allowed to leave open. The banner stays until the state changes, and the
/// primary button beside it becomes the labelled retry.
///
/// Lifted out of the pay step, where it was `_PayError`, once the shop
/// checkout grew a byte-identical copy of it. Two banners meant two places to
/// fix the day the danger tint moves.
class ErrorBanner extends StatelessWidget {
  const ErrorBanner({super.key, required this.message, this.fallback});

  final String message;

  /// Shown when [message] is empty — some transport failures arrive with
  /// nothing useful in them, and a blank red box is worse than no box.
  final String? fallback;

  @override
  Widget build(BuildContext context) {
    final danger = context.soma.danger;
    final text = message.isEmpty
        ? (fallback ??
            "Something went wrong. Check your connection and try again.")
        : message;
    return Semantics(
      liveRegion: true,
      container: true,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: context.soma.dangerTint,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.error_outline_rounded, color: danger, size: 20),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                text,
                style: context.text.caption.copyWith(color: danger),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
