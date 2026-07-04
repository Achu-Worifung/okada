import 'package:flutter/material.dart';

import '../../core/theme/colors.dart';

/// The rounded-square back chevron used at the top of secondary screens.
class SomaBackButton extends StatelessWidget {
  const SomaBackButton({super.key, this.onTap});

  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: 'Back',
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap ?? () => Navigator.of(context).maybePop(),
        child: Container(
          width: 44,
          height: 44,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: SomaColors.border, width: 1.5),
          ),
          child: const Icon(Icons.chevron_left, color: SomaColors.ink, size: 24),
        ),
      ),
    );
  }
}
