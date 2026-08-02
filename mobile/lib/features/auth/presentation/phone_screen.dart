import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import 'auth_controller.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/error_snack.dart';

/// Screen 02 — phone number entry. Requests an OTP, then advances to verify.
class PhoneScreen extends ConsumerStatefulWidget {
  const PhoneScreen({super.key});

  @override
  ConsumerState<PhoneScreen> createState() => _PhoneScreenState();
}

class _PhoneScreenState extends ConsumerState<PhoneScreen> {
  final _controller = TextEditingController();
  final _termsTap = TapGestureRecognizer();
  final _privacyTap = TapGestureRecognizer();
  bool _busy = false;

  @override
  void dispose() {
    _controller.dispose();
    _termsTap.dispose();
    _privacyTap.dispose();
    super.dispose();
  }

  String get _e164 => '+233${_controller.text.replaceAll(RegExp(r'\D'), '')}';
  bool get _valid => _controller.text.replaceAll(RegExp(r'\D'), '').length >= 9;

  /// True once the user has typed something that isn't yet a valid number, so we
  /// can explain the disabled button instead of leaving them guessing.
  bool get _typedButInvalid =>
      _controller.text.replaceAll(RegExp(r'\D'), '').isNotEmpty && !_valid;

  Future<void> _continue() async {
    setState(() => _busy = true);
    try {
      await ref.read(authControllerProvider.notifier).requestOtp(_e164);
      // Encode so the leading '+' survives URL query decoding.
      if (mounted) {
        context.push('/otp?phone=${Uri.encodeQueryComponent(_e164)}');
      }
    } catch (error) {
      // Requesting a code is idempotent from the user's side, so a network
      // blip shouldn't cost them the trip back to the button.
      if (mounted) {
        showErrorSnack(context, error, onRetry: _continue);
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
                      const SomaBackButton(),
                      const SizedBox(height: 32),
                      Text('Welcome to OkadaDrop', style: context.text.h1),
                      const SizedBox(height: 10),
                      Text(
                        'Enter your number to sign up or log in — '
                        "we'll text you a code.",
                        style: context.text.body,
                      ),
                      const SizedBox(height: 30),
                      Row(
                        // Pin both boxes to the shared field height explicitly so
                        // they always match. (Relying on CrossAxisAlignment.stretch
                        // is fragile under the IntrinsicHeight ancestor: the number
                        // field's InputDecorator resolves to its own intrinsic
                        // height there and ends up shorter than the country pill.)
                        crossAxisAlignment: CrossAxisAlignment.center,
                        children: [
                          Container(
                            height: SomaSpacing.fieldHeight,
                            padding: const EdgeInsets.symmetric(
                              horizontal: 14,
                            ),
                            decoration: BoxDecoration(
                              borderRadius: BorderRadius.circular(
                                SomaSpacing.radiusField,
                              ),
                              border: Border.all(
                                color: context.soma.border,
                                width: 1.5,
                              ),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const Text(
                                  '🇬🇭',
                                  style: TextStyle(fontSize: 18),
                                ),
                                const SizedBox(width: 6),
                                Text('+233', style: context.text.label),
                              ],
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: SizedBox(
                              height: SomaSpacing.fieldHeight,
                              child: TextField(
                                controller: _controller,
                                keyboardType: TextInputType.phone,
                                autofocus: true,
                                inputFormatters: [
                                  FilteringTextInputFormatter.digitsOnly,
                                ],
                                style: context.text.label,
                                textAlignVertical: TextAlignVertical.center,
                                onChanged: (_) => setState(() {}),
                                decoration: InputDecoration(
                                  hintText: '24 123 4567',
                                  contentPadding: const EdgeInsets.symmetric(
                                    horizontal: 16,
                                  ),
                                  enabledBorder: _border(context.soma.border),
                                  focusedBorder: _border(context.soma.primary),
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 14),
                      Text(
                        _typedButInvalid
                            ? 'Enter a valid Ghana number — at least 9 digits.'
                            : 'Standard SMS rates may apply.',
                        style: context.text.caption.copyWith(
                          color: _typedButInvalid ? context.soma.danger : null,
                        ),
                      ),
                      const Spacer(),
                      PrimaryButton(
                        label: 'Continue',
                        trailingArrow: true,
                        busy: _busy,
                        onPressed: _valid ? _continue : null,
                      ),
                      const SizedBox(height: 16),
                      Center(
                        child: Text.rich(
                          TextSpan(
                            text: 'By continuing you agree to our ',
                            style: context.text.small,
                            children: [
                              TextSpan(
                                text: 'Terms',
                                style: context.text.small.copyWith(
                                  color: context.soma.primary,
                                  fontWeight: FontWeight.w700,
                                ),
                                recognizer: _termsTap
                                  ..onTap = () => context.push('/legal/terms'),
                              ),
                              const TextSpan(text: ' & '),
                              TextSpan(
                                text: 'Privacy Policy',
                                style: context.text.small.copyWith(
                                  color: context.soma.primary,
                                  fontWeight: FontWeight.w700,
                                ),
                                recognizer: _privacyTap
                                  ..onTap = () =>
                                      context.push('/legal/privacy'),
                              ),
                            ],
                          ),
                          textAlign: TextAlign.center,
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

  OutlineInputBorder _border(Color color) => OutlineInputBorder(
    borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
    borderSide: BorderSide(color: color, width: 1.5),
  );
}
