import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/config/support_config.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../../../core/theme/palette.dart';

/// Help & Support — the common questions, and every way to reach a human.
class HelpSupportScreen extends StatelessWidget {
  const HelpSupportScreen({super.key});

  static const _faqs = <({String question, String answer})>[
    (
      question: 'How do deliveries work?',
      answer:
          'Set your pickup and drop-off, tell us what you\'re sending and who '
          'receives it, then pay in the app. A nearby rider accepts the job, '
          'picks the package up, and you watch it move live on the map until '
          'it\'s handed to your recipient.',
    ),
    (
      question: 'How do I pay?',
      answer:
          'Every delivery is prepaid in the app — with a saved Mobile Money '
          'account or through the Paystack checkout. Riders never handle '
          'cash, so there\'s nothing to settle at the door.',
    ),
    (
      question: 'My rider hasn\'t arrived — what do I do?',
      answer:
          'Open the delivery from Activity to see the rider\'s live position. '
          'If nothing is moving and you can\'t reach them, contact us with '
          'the delivery details and we\'ll chase it up.',
    ),
    (
      question: 'Can I cancel a booking?',
      answer:
          'Yes — any time before the rider picks the package up. After '
          'pickup, contact support instead so we can resolve it properly.',
    ),
    (
      question: 'What can\'t I send?',
      answer:
          'Anything illegal or dangerous: weapons, drugs, flammable goods, '
          'and items too fragile or heavy for a motorbike. Riders can refuse '
          'a package that looks unsafe. See the Terms of Service for the '
          'full list.',
    ),
    (
      question: 'How do I become a rider?',
      answer:
          'Go to Account and switch to Rider mode. Once you\'re online with '
          'location on, nearby jobs are offered to you and your earnings '
          'accrue per completed delivery.',
    ),
    (
      question: 'How do rider payouts work?',
      answer:
          'Your earnings build up per delivery and are shown on the Earnings '
          'screen, where you can withdraw the balance straight to your '
          'Mobile Money account. A fare clears a short while after drop-off '
          'before it can be withdrawn, and the Earnings screen shows anything '
          'still clearing or on hold.',
    ),
    (
      question: 'Why is some of my balance on hold?',
      answer:
          'A sender has reported a problem with one of your deliveries, so '
          'that fare is frozen while we review it. We look at both sides and '
          'then either release it to you or refund the sender — either way '
          'you\'ll get a notification, and the Earnings screen shows the '
          'amount in the meantime.',
    ),
    (
      question: 'How do refunds work?',
      answer:
          'If something went wrong with a completed delivery, report it from '
          'the delivery in Activity. That freezes the fare while we look into '
          'it. If we find in your favour it goes back to the method you paid '
          'with — through Paystack, so allow a few working days for it to '
          'show up. Report it within the window shown on the delivery; after '
          'that, message us instead.',
    ),
  ];

  Future<void> _open(BuildContext context, Uri uri) async {
    try {
      final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!ok) throw Exception('launch failed');
    } catch (_) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Could not open that on this device.')),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final whatsappDigits = SupportConfig.whatsapp.replaceAll(RegExp(r'\D'), '');

    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 6, 22, 0),
              child: Row(
                children: [
                  const SomaBackButton(),
                  const SizedBox(width: 14),
                  Text('Help & Support', style: context.text.h3),
                ],
              ),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(22, 20, 22, 30),
                children: [
                  Text('Talk to us', style: context.text.labelBold),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: _ContactButton(
                          icon: Icons.chat_outlined,
                          label: 'WhatsApp',
                          onTap: () => _open(
                            context,
                            Uri.parse('https://wa.me/$whatsappDigits'),
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: _ContactButton(
                          icon: Icons.mail_outline,
                          label: 'Email',
                          onTap: () => _open(
                            context,
                            Uri(
                              scheme: 'mailto',
                              path: SupportConfig.email,
                              query:
                                  'subject=${Uri.encodeComponent('OkadaDrop support')}',
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 28),
                  Text('Common questions', style: context.text.labelBold),
                  const SizedBox(height: 6),
                  for (var i = 0; i < _faqs.length; i++) ...[
                    _FaqTile(
                      question: _faqs[i].question,
                      answer: _faqs[i].answer,
                    ),
                    if (i != _faqs.length - 1)
                      Divider(height: 1, color: context.soma.divider),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// One of the equal-width contact actions at the top of the screen.
class _ContactButton extends StatelessWidget {
  const _ContactButton({
    required this.icon,
    required this.label,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 14),
        decoration: BoxDecoration(
          color: context.soma.surface,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
          border: Border.all(color: context.soma.border, width: 1.5),
        ),
        child: Column(
          children: [
            Icon(icon, size: 22, color: context.soma.primary),
            const SizedBox(height: 6),
            Text(
              label,
              style: context.text.caption.copyWith(
                color: context.soma.ink,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// An expandable question — tap to reveal the answer.
class _FaqTile extends StatefulWidget {
  const _FaqTile({required this.question, required this.answer});

  final String question;
  final String answer;

  @override
  State<_FaqTile> createState() => _FaqTileState();
}

class _FaqTileState extends State<_FaqTile> {
  bool _open = false;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: () => setState(() => _open = !_open),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 4),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: Text(widget.question, style: context.text.label)),
                const SizedBox(width: 10),
                AnimatedRotation(
                  turns: _open ? 0.5 : 0,
                  duration: const Duration(milliseconds: 180),
                  child: Icon(
                    Icons.keyboard_arrow_down_rounded,
                    size: 20,
                    color: context.soma.textSecondary,
                  ),
                ),
              ],
            ),
            AnimatedSize(
              duration: const Duration(milliseconds: 180),
              curve: Curves.easeOut,
              alignment: Alignment.topCenter,
              child: _open
                  ? Padding(
                      padding: const EdgeInsets.only(top: 8, right: 24),
                      child: Text(widget.answer, style: context.text.caption),
                    )
                  : const SizedBox(width: double.infinity),
            ),
          ],
        ),
      ),
    );
  }
}
