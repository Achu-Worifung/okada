import 'package:flutter/material.dart';

import '../../core/theme/spacing.dart';
import '../../core/theme/typography.dart';
import 'soma_back_button.dart';

/// The back chevron, a title, and an optional trailing action, at the top of a
/// pushed screen.
///
/// Six shop screens hand-built this row, each with the title as a bare `Text`
/// between a 44 dp button and a trailing control. On a 320 dp phone with the
/// system font at 200% — ordinary for these users, and a setting the app
/// promises to honour — the fixed title had nowhere to shrink to and the row
/// overflowed by 200 px. Sharing the row means the constraint is expressed
/// once: the title is the flexible element, and it ellipsizes.
class ScreenHeader extends StatelessWidget {
  const ScreenHeader({
    super.key,
    required this.title,
    this.trailing,
    this.onBack,
  });

  final String title;

  /// Sits at the far end of the row. Give it a real touch target; the header
  /// doesn't add padding around it.
  final Widget? trailing;

  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final gutter = somaGutter(context);
    return Padding(
      padding: EdgeInsets.fromLTRB(gutter, 6, gutter, 10),
      child: Row(
        children: [
          SomaBackButton(onTap: onBack),
          const SizedBox(width: 14),
          Expanded(
            child: Text(
              title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: context.text.h3,
            ),
          ),
          if (trailing != null) ...[
            const SizedBox(width: 8),
            // Flexible, not fixed: a text action ("My orders") at a large
            // system font is wide enough on a 320 dp phone to push itself off
            // the edge, and the title alone giving way isn't enough.
            Flexible(child: trailing!),
          ],
        ],
      ),
    );
  }
}
