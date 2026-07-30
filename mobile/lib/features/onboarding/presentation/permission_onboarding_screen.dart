import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:permission_handler/permission_handler.dart';

import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../../core/theme/palette.dart';

/// One-time onboarding shown right after sign-up. Primes the user for the two
/// permissions the app relies on — location (to find nearby riders and set the
/// pickup point) and notifications (delivery updates) — then triggers the OS
/// prompts. Gated by [AuthState.needsOnboarding]; runs once per device.
class PermissionOnboardingScreen extends ConsumerStatefulWidget {
  const PermissionOnboardingScreen({super.key});

  @override
  ConsumerState<PermissionOnboardingScreen> createState() =>
      _PermissionOnboardingScreenState();
}

class _PermissionOnboardingScreenState
    extends ConsumerState<PermissionOnboardingScreen> {
  static const _steps = <_PermStep>[
    _PermStep(
      asset: 'lib/assets/location.webp',
      title: 'Turn on location',
      body:
          'We use your location to set your pickup point and match you with the '
          'closest riders — so your package moves the moment you book.',
      allowLabel: 'Enable location',
      permission: Permission.location,
    ),
    _PermStep(
      asset: 'lib/assets/notification.webp',
      title: 'Stay in the loop',
      body:
          'Get notified the instant a rider accepts, arrives for pickup, and '
          'drops off — no need to keep the app open.',
      allowLabel: 'Turn on notifications',
      permission: Permission.notification,
    ),
  ];

  int _step = 0;
  bool _busy = false;

  Future<void> _allow() async {
    setState(() => _busy = true);
    try {
      await _steps[_step].permission.request();
    } catch (_) {
      // Some platforms (notably web) don't implement every permission and throw
      // on request. Treat that like a skip so onboarding never dead-ends —
      // consistent with the fail-soft handling in LocationService/PushService.
    } finally {
      if (mounted) setState(() => _busy = false);
    }
    await _advance();
  }

  Future<void> _advance() async {
    if (_step < _steps.length - 1) {
      setState(() => _step++);
      return;
    }
    await ref.read(authControllerProvider.notifier).completeOnboarding();
    if (mounted) context.go('/home');
  }

  /// The Lyft-style personal beat: the first step greets the user by the name
  /// they just gave us, so onboarding reads as one continuous conversation.
  String _titleFor(int index) {
    final step = _steps[index];
    if (index != 0) return step.title;
    final name = ref.read(authControllerProvider).user?.name?.trim();
    if (name == null || name.isEmpty) return step.title;
    final first = name.split(RegExp(r'\s+')).first;
    return 'Great to meet you, $first.\n${step.title}';
  }

  @override
  Widget build(BuildContext context) {
    final step = _steps[_step];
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
                      _StepDots(count: _steps.length, active: _step),
                      const SizedBox(height: 8),
                      Align(
                        alignment: Alignment.centerRight,
                        child: TextButton(
                          onPressed: _busy ? null : _advance,
                          child: Text(
                            'Not now',
                            style: context.text.label.copyWith(
                              color: context.soma.textSecondary,
                            ),
                          ),
                        ),
                      ),
                      const Spacer(),
                      Center(
                        child: Image.asset(
                          step.asset,
                          height: 240,
                          fit: BoxFit.contain,
                        ),
                      ),
                      const SizedBox(height: 32),
                      Text(_titleFor(_step), style: context.text.h1),
                      const SizedBox(height: 12),
                      Text(step.body, style: context.text.body),
                      const Spacer(),
                      PrimaryButton(
                        label: step.allowLabel,
                        busy: _busy,
                        onPressed: _allow,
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

class _PermStep {
  const _PermStep({
    required this.asset,
    required this.title,
    required this.body,
    required this.allowLabel,
    required this.permission,
  });

  final String asset;
  final String title;
  final String body;
  final String allowLabel;
  final Permission permission;
}

/// Progress indicator — a filled bar for the active step, muted for the rest.
class _StepDots extends StatelessWidget {
  const _StepDots({required this.count, required this.active});

  final int count;
  final int active;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: List.generate(count, (i) {
        return Expanded(
          child: Container(
            height: 4,
            margin: EdgeInsets.only(right: i == count - 1 ? 0 : 8),
            decoration: BoxDecoration(
              color: i <= active ? context.soma.primary : context.soma.border,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
        );
      }),
    );
  }
}
