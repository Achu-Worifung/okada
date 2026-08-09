import 'package:flutter/material.dart';

import '../../core/theme/typography.dart';
import '../../core/theme/palette.dart';

/// A selectable place/address row: round icon + title + subtitle.
/// Reused on the home, route and destination-search screens.
class PlaceTile extends StatelessWidget {
  const PlaceTile({
    super.key,
    required this.title,
    required this.subtitle,
    this.icon = Icons.location_on_outlined,
    this.onTap,
  });

  final String title;
  final String subtitle;
  final IconData icon;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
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
                // `surfaceRaised`, not `bgSoft`. The two are interchangeable in
                // light (both one hair off white), and they are not in dark:
                // `bgSoft` resolves to the scheme's own backdrop, which is the
                // scaffold colour, so the chip disappeared and left the glyph
                // floating. `surfaceRaised` is the token that means "one tonal
                // step above the canvas" in both schemes, which is what a chip
                // is. See the same swap across the other seven fills.
                color: context.soma.surfaceRaised,
                shape: BoxShape.circle,
              ),
              child: Icon(icon, size: 18, color: context.soma.textSlate),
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
                    style: context.text.label,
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
