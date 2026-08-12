import 'package:flutter/material.dart';

import '../../core/theme/typography.dart';
import '../../core/theme/palette.dart';

/// Asks before something the user can't take back.
///
/// The app had four hand-built copies of this dialog and, in the two places it
/// mattered most, none at all: adding from a second store silently destroyed a
/// cart, and cancelling a paid order fired on a single tap from the position
/// where "Track delivery" sits on every other order.
///
/// Two rules the shape encodes, from the project's own copy guidance:
///  * the title names the specific thing, never "Are you sure?";
///  * the confirm button names the action ("Cancel order"), never "Yes" — a
///    dialog about cancelling an order must not offer a button called
///    "Cancel", which is the one ambiguity this API exists to prevent.
///
/// Returns true only on explicit confirmation; a dismissed dialog is a no.
Future<bool> confirmAction(
  BuildContext context, {
  required String title,
  required String message,
  required String confirmLabel,
  String keepLabel = 'Go back',
  bool destructive = true,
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
          style: TextButton.styleFrom(minimumSize: const Size(64, 48)),
          child: Text(
            keepLabel,
            style: context.text.labelBold
                .copyWith(color: context.soma.textSecondary),
          ),
        ),
        TextButton(
          onPressed: () => Navigator.of(context).pop(true),
          style: TextButton.styleFrom(minimumSize: const Size(64, 48)),
          child: Text(
            confirmLabel,
            style: context.text.labelBold.copyWith(
              color:
                  destructive ? context.soma.danger : context.soma.primary,
            ),
          ),
        ),
      ],
    ),
  );
  return result == true;
}
