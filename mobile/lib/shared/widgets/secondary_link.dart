import 'package:flutter/material.dart';

/// The quiet tap target that sits under a [PrimaryButton].
///
/// Extracted because it had already been copy-pasted twice and drifted: the
/// welcome screen padded it `horizontal: 12`, the rider intro `horizontal: 16`,
/// and the gap above it was 10 on one screen and 8 on the other. Same role,
/// same structure, three different numbers — which is the product register's
/// one unforgivable failure, since here consistency *is* the affordance.
///
/// It owns three things its call sites kept getting individually right and
/// collectively inconsistent: a 48dp minimum target (Material's floor, and the
/// height is a *minimum* so the row still grows with the system font), a single
/// merged accessible name, and the `button` semantic that a bare `InkWell`
/// around a `Text` never announces.
class SecondaryLink extends StatelessWidget {
  const SecondaryLink({
    super.key,
    required this.label,
    required this.child,
    this.onTap,
  });

  /// The whole phrase, as one announcement. Emphasis inside [child] is a
  /// visual decision; a screen reader should not hear it as two separate runs.
  final String label;

  final Widget child;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Semantics(
        button: true,
        enabled: onTap != null,
        label: label,
        excludeSemantics: true,
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: onTap,
          child: Container(
            constraints: const BoxConstraints(minHeight: 48),
            alignment: Alignment.center,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: child,
          ),
        ),
      ),
    );
  }
}
