import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/colors.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import 'auth_controller.dart';

/// Screen 03 — verify the SMS code. On success the auth state flips and the
/// router redirects to the home screen.
class OtpScreen extends ConsumerStatefulWidget {
  const OtpScreen({super.key, required this.phone});

  final String phone;

  @override
  ConsumerState<OtpScreen> createState() => _OtpScreenState();
}

class _OtpScreenState extends ConsumerState<OtpScreen> {
  final _controller = TextEditingController();
  bool _busy = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  bool get _valid => _controller.text.length >= 6;

  Future<void> _verify() async {
    setState(() => _busy = true);
    try {
      await ref.read(authControllerProvider.notifier).verifyOtp(widget.phone, _controller.text);
      if (mounted) context.go('/home');
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(asApiException(error).message)),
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
        child: Padding(
          padding: const EdgeInsets.fromLTRB(26, 6, 26, 26),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SomaBackButton(),
              const SizedBox(height: 32),
              Text('Verify your number', style: SomaText.h1),
              const SizedBox(height: 10),
              Text.rich(
                TextSpan(
                  text: 'Enter the 6-digit code sent to\n',
                  style: SomaText.body,
                  children: [
                    TextSpan(
                      text: widget.phone,
                      style: SomaText.label.copyWith(color: SomaColors.ink),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 30),
              SizedBox(
                height: 64,
                child: TextField(
                  controller: _controller,
                  keyboardType: TextInputType.number,
                  autofocus: true,
                  maxLength: 6,
                  inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                  textAlign: TextAlign.center,
                  style: SomaText.h2.copyWith(letterSpacing: 14),
                  onChanged: (_) => setState(() {}),
                  decoration: InputDecoration(
                    counterText: '',
                    enabledBorder: _border(SomaColors.border),
                    focusedBorder: _border(SomaColors.primary),
                  ),
                ),
              ),
              const SizedBox(height: 14),
              Text('Resend code in 0:24', style: SomaText.caption),
              const Spacer(),
              PrimaryButton(label: 'Verify', busy: _busy, onPressed: _valid ? _verify : null),
            ],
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
