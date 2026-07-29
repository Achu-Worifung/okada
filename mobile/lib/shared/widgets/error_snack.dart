import 'package:flutter/material.dart';

import '../../core/network/dio_client.dart';
import '../../core/theme/palette.dart';

/// Reports a failure and, where the action can simply be tried again, offers to
/// do it.
///
/// Every failure path used to end at a bare SnackBar: it named the problem and
/// then left the user to find their own way back to the button. On intermittent
/// mobile data the overwhelmingly common failure is one that would succeed on a
/// second attempt, so the retry belongs on the message itself rather than
/// somewhere the user has to go looking for.
void showErrorSnack(
  BuildContext context,
  Object error, {
  VoidCallback? onRetry,
}) {
  final message = asApiException(error).message;
  final messenger = ScaffoldMessenger.of(context);
  // Replace rather than queue: a stale failure behind a fresh one is noise.
  messenger.hideCurrentSnackBar();
  messenger.showSnackBar(
    SnackBar(
      content: Text(message),
      // Long enough to read a sentence and reach for the action, which the
      // 4-second default doesn't reliably allow one-handed on the move.
      duration: Duration(seconds: onRetry == null ? 4 : 8),
      behavior: SnackBarBehavior.floating,
      action: onRetry == null
          ? null
          : SnackBarAction(
              label: 'Retry',
              textColor: context.soma.primary,
              onPressed: onRetry,
            ),
    ),
  );
}
