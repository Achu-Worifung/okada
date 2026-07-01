import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/colors.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';

/// Rider flow (screens 13–16) — stubbed shell for a follow-up iteration.
///
/// The backend rider module (availability, profile) and the delivery lifecycle
/// endpoints the rider app will drive already exist; this screen is the entry
/// point those features will be built onto.
class RiderHomeScreen extends StatelessWidget {
  const RiderHomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Icon(Icons.two_wheeler, size: 64, color: SomaColors.primary),
              const SizedBox(height: 16),
              Text('Rider mode', textAlign: TextAlign.center, style: SomaText.h2),
              const SizedBox(height: 10),
              Text(
                'Online status, job requests, navigation and earnings are coming in '
                'the next iteration. The backend already exposes the rider endpoints.',
                textAlign: TextAlign.center,
                style: SomaText.body,
              ),
              const SizedBox(height: 28),
              PrimaryButton(label: 'Back to home', onPressed: () => context.go('/home')),
            ],
          ),
        ),
      ),
    );
  }
}
