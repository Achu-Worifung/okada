import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/app_text_field.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../auth/presentation/auth_controller.dart';

/// One-time step right after the first sign-in: capture the user's name so the
/// rider knows who they're picking up from. Gated by [AuthState.needsProfile];
/// once the profile is saved the router advances to the permission onboarding.
class NameScreen extends ConsumerStatefulWidget {
  const NameScreen({super.key});

  @override
  ConsumerState<NameScreen> createState() => _NameScreenState();
}

class _NameScreenState extends ConsumerState<NameScreen> {
  final _controller = TextEditingController();
  bool _busy = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  bool get _valid => _controller.text.trim().length >= 2;

  Future<void> _continue() async {
    setState(() => _busy = true);
    try {
      await ref
          .read(authControllerProvider.notifier)
          .updateProfile(name: _controller.text.trim());
      // No navigation here — saving the name flips [AuthState.needsProfile]
      // and the router redirect carries the session to the next step.
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(asApiException(error).message)));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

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
                  padding: const EdgeInsets.fromLTRB(26, 6, 26, 26),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const SizedBox(height: 44),
                      Text("What's your name?", style: SomaText.h1),
                      const SizedBox(height: 10),
                      Text(
                        'Your rider sees your first name when they '
                        'pick up your package.',
                        style: SomaText.body,
                      ),
                      const SizedBox(height: 30),
                      AppTextField(
                        controller: _controller,
                        hintText: 'First and last name',
                        keyboardType: TextInputType.name,
                        textCapitalization: TextCapitalization.words,
                        autofocus: true,
                        onChanged: (_) => setState(() {}),
                      ),
                      const Spacer(),
                      PrimaryButton(
                        label: 'Continue',
                        trailingArrow: true,
                        busy: _busy,
                        onPressed: _valid ? _continue : null,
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
