import 'package:flutter/material.dart';

import '../../core/theme/palette.dart';
import '../../core/theme/typography.dart';

/// Stands in for the suggestion list when a place search fails.
///
/// Search errors used to be swallowed, which drew a dead network exactly like
/// "nothing matches": the sender retypes the same address, gets the same blank
/// list, and concludes the app can't find where they live. Failing in place —
/// with the retry on the message rather than somewhere they have to go looking
/// — is the difference between a bug report and a second tap.
class SearchError extends StatelessWidget {
  const SearchError({super.key, required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    // Laid out on PlaceTile's geometry so it drops into the same list without
    // the rows shifting around it.
    return Padding(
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
            child: Icon(
              Icons.cloud_off_outlined,
              size: 18,
              color: context.soma.danger,
            ),
          ),
          const SizedBox(width: 14),
          Expanded(child: Text(message, style: context.text.label)),
          TextButton(
            onPressed: onRetry,
            style: TextButton.styleFrom(foregroundColor: context.soma.primary),
            child: const Text('Retry'),
          ),
        ],
      ),
    );
  }
}
