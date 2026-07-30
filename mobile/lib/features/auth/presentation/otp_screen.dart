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

  final _controller = TextEditingController();
  bool _busy = false;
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

  bool get _valid => _controller.text.length >= 6;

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
    }
  }

  Future<void> _verify() async {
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
                  padding: const EdgeInsets.fromLTRB(26, 6, 26, 26),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const SomaBackButton(),
                      const SizedBox(height: 32),
                      Text('Code sent — check\nyour texts', style: context.text.h1),
                      const SizedBox(height: 10),
                      Text.rich(
                        TextSpan(
                          text: 'Enter the 6-digit code we sent to\n',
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
                      const SizedBox(height: 30),
                      SizedBox(
                        height: SomaSpacing.fieldHeight,
                        child: TextField(
                          controller: _controller,
                          keyboardType: TextInputType.number,
                          autofocus: true,
                          maxLength: 6,
                          textAlignVertical: TextAlignVertical.center,
                          inputFormatters: [
                            FilteringTextInputFormatter.digitsOnly,
                          ],
                          textAlign: TextAlign.center,
                          style: context.text.h2.copyWith(letterSpacing: 14),
                          onChanged: (_) => setState(() {}),
                          decoration: InputDecoration(
                            counterText: '',
                            enabledBorder: _border(context.soma.border),
                            focusedBorder: _border(context.soma.primary),
                          ),
                        ),
                      ),
                      const SizedBox(height: 14),
                      if (_resendSeconds > 0)
                        Text(
                          'Problems receiving the code? Resend in '
                          '0:${_resendSeconds.toString().padLeft(2, '0')}',
                          style: context.text.caption,
                        )
                      else
                        GestureDetector(
                          onTap: _resend,
                          child: Text(
                            'Problems receiving the code? Resend it',
                            style: context.text.caption.copyWith(
                              color: context.soma.primary,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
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
