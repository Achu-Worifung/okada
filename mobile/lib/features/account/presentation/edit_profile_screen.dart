import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/app_text_field.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../auth/presentation/auth_controller.dart';

/// Edit the profile name. The avatar initial is derived server-side.
class EditProfileScreen extends ConsumerStatefulWidget {
  const EditProfileScreen({super.key});

  @override
  ConsumerState<EditProfileScreen> createState() => _EditProfileScreenState();
}

class _EditProfileScreenState extends ConsumerState<EditProfileScreen> {
  late final TextEditingController _controller;
  bool _busy = false;

  String get _currentName => ref.read(authControllerProvider).user?.name ?? '';

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(text: _currentName);
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  bool get _valid {
    final name = _controller.text.trim();
    return name.isNotEmpty && name != _currentName;
  }

  Future<void> _save() async {
    setState(() => _busy = true);
    try {
      await ref
          .read(authControllerProvider.notifier)
          .updateProfile(name: _controller.text.trim());
      if (mounted) context.pop();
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
                      const SomaBackButton(),
                      const SizedBox(height: 32),
                      Text('Edit your\nprofile', style: SomaText.h1),
                      const SizedBox(height: 10),
                      Text(
                        'This is the name senders and riders will see.',
                        style: SomaText.body,
                      ),
                      const SizedBox(height: 30),
                      AppTextField(
                        controller: _controller,
                        hintText: 'Your name',
                        keyboardType: TextInputType.name,
                        onChanged: (_) => setState(() {}),
                      ),
                      const Spacer(),
                      PrimaryButton(
                        label: 'Save',
                        busy: _busy,
                        onPressed: _valid ? _save : null,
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
