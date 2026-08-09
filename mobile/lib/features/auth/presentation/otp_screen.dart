import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import 'auth_controller.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/error_snack.dart';

/// Screen 03 — verify the SMS code. On success the auth state flips and the
/// router redirects to the home screen.
class OtpScreen extends ConsumerStatefulWidget {
  const OtpScreen({super.key, required this.phone});

  final String phone;

  @override
  ConsumerState<OtpScreen> createState() => _OtpScreenState();
}

class _OtpScreenState extends ConsumerState<OtpScreen> {
  static const _resendCooldown = 30;
  static const _codeLength = 6;

  final _controller = TextEditingController();
  bool _busy = false;

  /// Separate from [_busy]: the resend link is not the primary button, and a
  /// second tap while the first request is in flight sent two codes — which
  /// invalidates the one the user is already reading off their lock screen.
  bool _resending = false;
  Timer? _resendTimer;
  int _resendSeconds = _resendCooldown;

  @override
  void initState() {
    super.initState();
    _startResendCountdown();
  }

  @override
  void dispose() {
    _resendTimer?.cancel();
    _controller.dispose();
    super.dispose();
  }

  bool get _valid => _controller.text.length == _codeLength;

  void _startResendCountdown() {
    _resendTimer?.cancel();
    _resendSeconds = _resendCooldown;
    _resendTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      setState(() {
        _resendSeconds--;
        if (_resendSeconds <= 0) timer.cancel();
      });
    });
  }

  Future<void> _resend() async {
    if (_resending) return;
    setState(() => _resending = true);
    try {
      await ref.read(authControllerProvider.notifier).requestOtp(widget.phone);
      if (mounted) {
        setState(_startResendCountdown);
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('We sent you a new code.')),
        );
      }
    } catch (error) {
      if (mounted) {
        showErrorSnack(context, error, onRetry: _resend);
      }
    } finally {
      if (mounted) setState(() => _resending = false);
    }
  }

  Future<void> _verify() async {
    if (_busy || !_valid) return;
    setState(() => _busy = true);
    try {
      await ref
          .read(authControllerProvider.notifier)
          .verifyOtp(widget.phone, _controller.text);
      if (mounted) context.go('/home');
    } catch (error) {
      // Only offer a retry when the request didn't land. A rejected code is
      // something the user has to fix, and a Retry button there would just
      // resubmit the same wrong digits.
      if (mounted) {
        final failed = asApiException(error);
        showErrorSnack(
          context,
          error,
          onRetry: failed.statusCode == null ? _verify : null,
        );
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
                  // Shared with phone and the terms gate — see phone_screen.
                  padding: EdgeInsets.fromLTRB(
                    somaGutter(context),
                    SomaSpacing.xs,
                    somaGutter(context),
                    SomaSpacing.screenPadding,
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const SomaBackButton(),
                      const SizedBox(height: SomaSpacing.xxl),
                      // No hard `\n`. A break tuned to one width soft-wraps
                      // inside itself once the system font grows, which is how
                      // the welcome headline ended up shipping four ragged
                      // lines. This copy is short enough that the measure can
                      // have it.
                      Text('Check your texts', style: context.text.h1),
                      const SizedBox(height: SomaSpacing.sm),
                      Text.rich(
                        TextSpan(
                          text: 'Enter the 6-digit code we sent to ',
                          style: context.text.body,
                          children: [
                            TextSpan(
                              text: widget.phone,
                              style: context.text.label.copyWith(
                                color: context.soma.ink,
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: SomaSpacing.xl),
                      SizedBox(
                        height: SomaSpacing.fieldHeight,
                        // Merged, not wrapped — see phone_screen: a bare
                        // Semantics parent leaves the label on a node the
                        // screen reader never focuses.
                        child: MergeSemantics(
                          child: Semantics(
                            label: 'Verification code, 6 digits',
                            child: TextField(
                              controller: _controller,
                              enabled: !_busy,
                              keyboardType: TextInputType.number,
                              autofocus: true,
                              maxLength: _codeLength,
                              // Android reads the code out of the SMS and offers
                              // it. This is the single biggest thing this screen
                              // can do for someone one-handed on the street, and
                              // it was missing.
                              autofillHints: const [AutofillHints.oneTimeCode],
                              textInputAction: TextInputAction.done,
                              onSubmitted: (_) => _verify(),
                              textAlignVertical: TextAlignVertical.center,
                              inputFormatters: [
                                FilteringTextInputFormatter.digitsOnly,
                              ],
                              textAlign: TextAlign.center,
                              style: context.text.h2.copyWith(
                                letterSpacing: 14,
                              ),
                              onChanged: (_) => setState(() {}),
                              decoration: InputDecoration(
                                counterText: '',
                                // Optical: letter-spacing is applied after the
                                // last glyph too, so a centred run of digits sits
                                // half a space left of true centre. Half the
                                // tracking back on the left cancels it.
                                contentPadding: const EdgeInsets.only(left: 14),
                                enabledBorder: _border(context.soma.border),
                                disabledBorder: _border(context.soma.border),
                                focusedBorder: _border(context.soma.primary),
                              ),
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(height: SomaSpacing.sm),
                      _ResendLine(
                        secondsLeft: _resendSeconds,
                        busy: _resending,
                        onResend: _resend,
                      ),
                      // See phone_screen: a floor under the slack, because
                      // `Spacer` has none and the keyboard is up on arrival.
                      const SizedBox(height: SomaSpacing.xl),
                      const Spacer(),
                      PrimaryButton(
                        label: 'Verify',
                        busy: _busy,
                        onPressed: _valid ? _verify : null,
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

/// "Resend in 0:24", then a real button.
///
/// The live half used to be a [GestureDetector] wrapped straight around 13dp
/// caption text: a ~17dp target for the only escape hatch on the screen, on the
/// screen a user reaches precisely when something has gone wrong. It is a
/// [TextButton] at Material's 48dp floor now, like every other text action in
/// the app. Both halves keep the same left edge as the field above them, so the
/// line doesn't shift when the countdown ends.
class _ResendLine extends StatelessWidget {
  const _ResendLine({
    required this.secondsLeft,
    required this.busy,
    required this.onResend,
  });

  final int secondsLeft;
  final bool busy;
  final VoidCallback onResend;

  @override
  Widget build(BuildContext context) {
    if (secondsLeft > 0) {
      return SizedBox(
        height: 48,
        child: Align(
          alignment: Alignment.centerLeft,
          child: Text(
            'Problems receiving the code? Resend in '
            '0:${secondsLeft.toString().padLeft(2, '0')}',
            style: context.text.caption,
          ),
        ),
      );
    }
    return Align(
      alignment: Alignment.centerLeft,
      child: TextButton(
        onPressed: busy ? null : onResend,
        style: TextButton.styleFrom(
          minimumSize: const Size(0, 48),
          padding: EdgeInsets.zero,
          foregroundColor: context.soma.primary,
        ),
        child: Text(
          'Problems receiving the code? Resend it',
          style: context.text.caption.copyWith(
            color: context.soma.primary,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }
}
