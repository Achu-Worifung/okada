import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/palette.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/error_snack.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../support/domain/legal_content.dart';

/// Sign-up consent gate. A new account — and any account after [termsVersion]
/// is bumped — must scroll through the whole Terms of Service and tap agree
/// before it can go any further; the acceptance is then recorded on the
/// user's profile as the audit trail behind the liability terms.
///
/// Gated by [AuthState.needsTerms]: the router carries the session here first,
/// ahead of the name and permission steps, and once the user accepts it
/// carries them on to the next step. Like the name step, this screen does no
/// navigation of its own — accepting flips the state and the redirect follows.
class TermsConsentScreen extends ConsumerStatefulWidget {
  const TermsConsentScreen({super.key});

  @override
  ConsumerState<TermsConsentScreen> createState() => _TermsConsentScreenState();
}

class _TermsConsentScreenState extends ConsumerState<TermsConsentScreen> {
  final _scroll = ScrollController();

  /// The agree button stays disabled until the user has scrolled to the end of
  /// the document — the point of the gate is that they were shown all of it,
  /// not that they tapped past it.
  bool _reachedEnd = false;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(_onScroll);
    // A document short enough to fit without scrolling is already fully shown,
    // so unlock immediately once we can measure it.
    WidgetsBinding.instance.addPostFrameCallback((_) => _evaluateFit());
  }

  @override
  void dispose() {
    _scroll.removeListener(_onScroll);
    _scroll.dispose();
    super.dispose();
  }

  void _evaluateFit() {
    if (!mounted || !_scroll.hasClients) return;
    if (_scroll.position.maxScrollExtent <= 0) {
      setState(() => _reachedEnd = true);
    }
  }

  void _onScroll() {
    if (_reachedEnd || !_scroll.hasClients) return;
    final pos = _scroll.position;
    // A small slack so a fling that stops a pixel short still counts.
    if (pos.pixels >= pos.maxScrollExtent - 24) {
      setState(() => _reachedEnd = true);
    }
  }

  Future<void> _jumpToEnd() async {
    if (!_scroll.hasClients) return;
    await _scroll.animateTo(
      _scroll.position.maxScrollExtent,
      duration: const Duration(milliseconds: 450),
      curve: Curves.easeOutCubic,
    );
  }

  Future<void> _accept() async {
    setState(() => _busy = true);
    try {
      await ref.read(authControllerProvider.notifier).acceptTerms();
      // No navigation here — recording the acceptance flips
      // [AuthState.needsTerms] and the router redirect carries the session on.
    } catch (error) {
      if (mounted) showErrorSnack(context, error, onRetry: _accept);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final doc = termsOfService;
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(26, 20, 26, 20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Before you start', style: context.text.h1),
              const SizedBox(height: 10),
              Text(
                'Please read our terms in full and agree at the bottom. They '
                'set out how OkadaDrop works and who is responsible when a '
                'delivery goes wrong.',
                style: context.text.body,
              ),
              const SizedBox(height: 18),
              Expanded(
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: context.soma.bgSofter,
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: context.soma.border, width: 1.5),
                  ),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(18),
                    child: Stack(
                      children: [
                        Scrollbar(
                          controller: _scroll,
                          child: ListView(
                            controller: _scroll,
                            padding: const EdgeInsets.fromLTRB(18, 18, 18, 24),
                            children: [
                              Text(doc.title, style: context.text.h3),
                              const SizedBox(height: 4),
                              Text(doc.updated, style: context.text.caption),
                              const SizedBox(height: 14),
                              Text(doc.intro, style: context.text.body),
                              for (final section in doc.sections) ...[
                                const SizedBox(height: 22),
                                Text(
                                  section.heading,
                                  style: context.text.labelBold,
                                ),
                                const SizedBox(height: 8),
                                Text(section.body, style: context.text.body),
                              ],
                              const SizedBox(height: 4),
                              // A tiny anchor line so reaching the true bottom is
                              // unambiguous once the last section has been read.
                              Text(
                                '— End of terms —',
                                style: context.text.caption,
                                textAlign: TextAlign.center,
                              ),
                            ],
                          ),
                        ),
                        // While there is more to read, fade the bottom edge and
                        // offer a tap that scrolls to the end — which also keeps
                        // the gate reachable for anyone who can't drag-scroll.
                        if (!_reachedEnd)
                          Positioned(
                            left: 0,
                            right: 0,
                            bottom: 0,
                            child: _ScrollCue(onTap: _jumpToEnd),
                          ),
                      ],
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 14),
              Text(
                _reachedEnd
                    ? 'By tapping “I agree” you accept the Terms of Service '
                        '(version $termsVersion).'
                    : 'Scroll to the end of the terms to continue.',
                style: context.text.small.copyWith(
                  color: _reachedEnd
                      ? context.soma.textMuted
                      : context.soma.textSecondary,
                ),
              ),
              const SizedBox(height: 10),
              PrimaryButton(
                label: 'I agree — continue',
                trailingArrow: true,
                busy: _busy,
                onPressed: _reachedEnd ? _accept : null,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The "keep reading" affordance pinned to the bottom of the scroll box: a soft
/// fade so text doesn't end at a hard edge, and a tappable chip that scrolls to
/// the end for people who can't (or would rather not) drag through it.
class _ScrollCue extends StatelessWidget {
  const _ScrollCue({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final surface = context.soma.bgSofter;
    return SizedBox(
      height: 64,
      child: Stack(
        children: [
          // Decorative fade only — let pointers through so a drag that starts
          // in this strip still scrolls the terms.
          Positioned.fill(
            child: IgnorePointer(
              child: DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [surface.withValues(alpha: 0), surface],
                    stops: const [0, 0.7],
                  ),
                ),
              ),
            ),
          ),
          Align(
            alignment: Alignment.bottomCenter,
            child: Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Semantics(
                button: true,
                label: 'Scroll to the end of the terms',
                child: InkWell(
                  onTap: onTap,
                  borderRadius: BorderRadius.circular(20),
                  child: Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 14,
                      vertical: 7,
                    ),
                    decoration: BoxDecoration(
                      color: context.soma.primaryTint,
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: context.soma.primaryTintBorder),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          'Read to the end',
                          style: context.text.small.copyWith(
                            color: context.soma.primaryTextOnTint,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(width: 4),
                        Icon(
                          Icons.keyboard_arrow_down,
                          size: 18,
                          color: context.soma.primaryTextOnTint,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
