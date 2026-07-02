import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';

/// Screen 01 — brand, value proposition and role selection.
class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: constraints.maxHeight),
              child: IntrinsicHeight(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(26, 12, 26, 26),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Container(
                            width: 30,
                            height: 30,
                            decoration: BoxDecoration(
                              color: SomaColors.primary,
                              borderRadius: BorderRadius.circular(9),
                            ),
                            child: const Icon(
                              Icons.inventory_2_outlined,
                              color: Colors.white,
                              size: 17,
                            ),
                          ),
                          const SizedBox(width: 9),
                          Text('Soma', style: SomaText.h2),
                        ],
                      ),
                      const SizedBox(height: 26),
                      AspectRatio(
                        aspectRatio: 1.6,
                        child: Container(
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(22),
                            color: SomaColors.bgSofter,
                          ),
                          child: Center(
                            child: Icon(
                              Icons.delivery_dining,
                              size: 72,
                              color: SomaColors.textMuted,
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(height: 26),
                      Text(
                        'Send anything,\nacross the city.',
                        style: SomaText.display,
                      ),
                      const SizedBox(height: 12),
                      Text(
                        'Book a rider to pick up and deliver your package in minutes — no middleman.',
                        style: SomaText.body,
                      ),
                      const Spacer(),
                      _RoleCard(
                        title: 'Send a package',
                        subtitle: 'Request a pickup now',
                        icon: Icons.inventory_2_outlined,
                        highlighted: true,
                        onTap: () => context.push('/phone'),
                      ),
                      const SizedBox(height: 12),
                      _RoleCard(
                        title: 'Become a rider',
                        subtitle: 'Earn delivering packages',
                        icon: Icons.two_wheeler_outlined,
                        onTap: () => context.push('/phone'),
                      ),
                      const SizedBox(height: 20),
                      Center(
                        child: GestureDetector(
                          onTap: () => context.push('/phone'),
                          child: Text.rich(
                            TextSpan(
                              text: 'Already have an account? ',
                              style: SomaText.label.copyWith(
                                color: SomaColors.textSecondary,
                                fontWeight: FontWeight.w500,
                              ),
                              children: [
                                TextSpan(
                                  text: 'Log in',
                                  style: SomaText.label.copyWith(
                                    color: SomaColors.primary,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _RoleCard extends StatelessWidget {
  const _RoleCard({
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.onTap,
    this.highlighted = false,
  });

  final String title;
  final String subtitle;
  final IconData icon;
  final VoidCallback onTap;
  final bool highlighted;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: highlighted ? SomaColors.primaryTint : SomaColors.surface,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
          border: Border.all(
            color: highlighted
                ? SomaColors.primaryTintBorder
                : SomaColors.border,
            width: 1.5,
          ),
        ),
        child: Row(
          children: [
            Container(
              width: 44,
              height: 44,
              decoration: BoxDecoration(
                color: highlighted ? SomaColors.primary : SomaColors.bgSofter,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Icon(
                icon,
                color: highlighted ? Colors.white : SomaColors.ink,
                size: 22,
              ),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: SomaText.titleM),
                  const SizedBox(height: 2),
                  Text(
                    subtitle,
                    style: SomaText.caption.copyWith(
                      color: highlighted
                          ? SomaColors.primaryTextOnTint
                          : SomaColors.textSecondary,
                    ),
                  ),
                ],
              ),
            ),
            Icon(
              Icons.chevron_right,
              color: highlighted ? SomaColors.primary : SomaColors.textMuted,
            ),
          ],
        ),
      ),
    );
  }
}
