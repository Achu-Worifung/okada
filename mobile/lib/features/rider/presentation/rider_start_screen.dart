import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/palette.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/error_snack.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/secondary_link.dart';
import '../../auth/domain/auth_entities.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../verification/domain/verification.dart';
import 'rider_intent_controller.dart';

/// What riding actually asks of you, shown once, before anything is committed.
///
/// This screen exists because "Become a rider" used to be the same button as
/// "Get started": it dropped a would-be rider into the sender app with their
/// intent thrown away. The path now ends here, and this is also where
/// `role = rider` is finally written — not at OTP.
///
/// Committing on the button rather than at sign-in buys three things. There is
/// a control here that already owns a busy state and a retry
/// ([PrimaryButton] + [showErrorSnack]), which a redirect does not. A mis-tap
/// on the welcome screen costs nothing, because the account stays a sender's
/// until someone reads this and says yes. And the two doors into the flow —
/// the welcome link and Account → Switch role — become the same door, which is
/// the only reason the second one could drop its confirmation dialog.
class RiderStartScreen extends ConsumerStatefulWidget {
  const RiderStartScreen({super.key});

  @override
  ConsumerState<RiderStartScreen> createState() => _RiderStartScreenState();
}

class _RiderStartScreenState extends ConsumerState<RiderStartScreen> {
  bool _busy = false;

  Future<void> _start() async {
    setState(() => _busy = true);
    // Held before the first await, and used instead of `context` afterwards.
    // Clearing the flag is what moves the router off this screen, so by the
    // time the push runs this widget may already be gone — and a `mounted`
    // guard in front of the push would silently swallow the hand-off, leaving
    // a freshly minted rider on the rider home wondering where verification
    // went. The router outlives the screen; navigate on it, not through it.
    final router = GoRouter.of(context);
    try {
      await ref
          .read(authControllerProvider.notifier)
          .updateProfile(role: UserRole.rider);
      // Order matters on a flaky connection: the role has to be written before
      // the flag is spent. Clearing first would drop a failed call back onto
      // the sender home with the intent gone and nothing to show for it.
      await ref.read(riderIntentProvider.notifier).clear();
      // Clearing settles the stack on `/rider`; the uploader is pushed on top,
      // so Back from a half-filled form lands on the rider home, not back here.
      router.push('/rider/verification');
    } catch (error) {
      // The flag survives the failure, so the router keeps them here and the
      // button is simply tappable again.
      if (mounted) showErrorSnack(context, error, onRetry: _start);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// The way out. Mandatory, not a courtesy: while the flag is set the router
  /// redirects every authenticated location back to this screen, so without an
  /// explicit exit the screen would be a trap and System Back would loop.
  Future<void> _notNow() async {
    if (_busy) return;
    await ref.read(riderIntentProvider.notifier).clear();
    // No navigation — clearing the flag recomputes `home`, and the redirect
    // carries them to the sender app.
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      // System Back means "not now", not "nothing happened". Intercept it so
      // the predictive Back gesture resolves the flag instead of bouncing off
      // the redirect.
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _notNow();
      },
      child: Scaffold(
        body: SafeArea(
          child: LayoutBuilder(
            builder: (context, constraints) => SingleChildScrollView(
              child: ConstrainedBox(
                constraints: BoxConstraints(minHeight: constraints.maxHeight),
                child: IntrinsicHeight(
                  child: Padding(
                    // See welcome_screen: the house gutter, which holds the
                    // reading measure on anything wider than a phone.
                    padding: EdgeInsets.fromLTRB(
                      somaGutter(context),
                      12,
                      somaGutter(context),
                      SomaSpacing.screenPadding,
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const SizedBox(height: SomaSpacing.xxl),
                        Text('Ride with OkadaDrop', style: context.text.h1),
                        const SizedBox(height: SomaSpacing.sm),
                        Text(
                          'Four documents, then we check them. Most riders are '
                          'approved within a day.',
                          style: context.text.body,
                        ),
                        const SizedBox(height: SomaSpacing.xxl),
                        // Read from the uploader's own enum rather than
                        // retyped. A hardcoded list here drifts the first time
                        // a document type changes, and the screen would be
                        // promising the wrong four things.
                        for (var i = 0; i < DocType.values.length; i++)
                          _Requirement(doc: DocType.values[i], index: i),
                        const SizedBox(height: SomaSpacing.sm),
                        // The reassurance closes the list rather than floating
                        // above the button. It is *about* the four documents —
                        // what we do with them and who never sees them — so it
                        // belongs to them, and anchoring it to the CTA instead
                        // left it stranded as an island with a dead band above
                        // it. Content top, action bottom is also the shape
                        // phone and name already use.
                        //
                        // An inset soft panel is how this system groups without
                        // reaching for a card or a second shadow.
                        Container(
                          padding: const EdgeInsets.all(SomaSpacing.md),
                          decoration: BoxDecoration(
                            color: context.soma.bgSofter,
                            borderRadius: BorderRadius.circular(
                              SomaSpacing.radiusCard,
                            ),
                          ),
                          child: Text(
                            'We check these to make sure every rider is who '
                            'they say they are. Senders never see your '
                            'documents.',
                            style: context.text.caption,
                          ),
                        ),
                        // A floor under the slack, then the slack. `Spacer` has
                        // no minimum, so on a small phone or at a large system
                        // font this is the only thing keeping the content from
                        // welding itself onto the button.
                        const SizedBox(height: SomaSpacing.xl),
                        const Spacer(),
                        PrimaryButton(
                          label: 'Start verification',
                          trailingArrow: true,
                          busy: _busy,
                          onPressed: _start,
                        ),
                        // Clear of the Signal Glow's tail; see welcome_screen.
                        const SizedBox(height: SomaSpacing.lg),
                        SecondaryLink(
                          label: 'Not now',
                          onTap: _busy ? null : _notNow,
                          child: Text(
                            'Not now',
                            textAlign: TextAlign.center,
                            style: context.text.label.copyWith(
                              color: context.soma.textSecondary,
                            ),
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
      ),
    );
  }
}

/// One required document: the app's place-tile vocabulary (38dp soft chip,
/// 15/600 title, 13 caption) with the truncation taken off.
///
/// [PlaceTile] itself is single-line and ellipsised, which is right for an
/// address and wrong here — at 200% system font size these hints have to wrap
/// rather than disappear behind an ellipsis. Same vocabulary, different
/// truncation rule.
class _Requirement extends StatefulWidget {
  const _Requirement({required this.doc, required this.index});

  final DocType doc;

  /// Position in the list, which sets the entrance delay.
  final int index;

  @override
  State<_Requirement> createState() => _RequirementState();
}

class _RequirementState extends State<_Requirement>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  static const _easeOutQuart = Cubic(0.25, 1, 0.5, 1);

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 320),
    );
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // A checklist reads as a checklist when it arrives a line at a time, so the
    // rows stagger rather than fading in as one block. It is the only motion on
    // the screen, and it is over in half a second.
    if (MediaQuery.of(context).disableAnimations) {
      _controller.value = 1;
    } else if (!_controller.isAnimating && _controller.value == 0) {
      Future.delayed(Duration(milliseconds: 60 * widget.index), () {
        if (mounted) _controller.forward();
      });
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final soma = context.soma;
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, child) {
        final t = _easeOutQuart.transform(_controller.value);
        return Opacity(
          opacity: t,
          // Transform, not padding: nudging the row into place must not ask the
          // column to lay itself out four more times.
          child: Transform.translate(
            offset: Offset(0, 8 * (1 - t)),
            child: child,
          ),
        );
      },
      child: Padding(
        // Bottom only, not symmetric. Symmetric 14 put 28dp between rows
        // against ~39dp of row content — barely 1.4:1 — so four documents that
        // are one set read as four separate statements. It also meant the gaps
        // written in the parent were not the gaps on screen: the declared 26
        // above the list was really 40.
        padding: const EdgeInsets.only(bottom: SomaSpacing.md),
        child: Row(
          // Top-aligned, because a hint that wraps to two lines must not drag
          // the chip down to the middle of the row.
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 38,
              height: 38,
              decoration: BoxDecoration(
                // `surfaceRaised`, not `bgSoft`: in dark the latter resolves to
                // SomaDarkColors.bg — the scaffold's own colour — so the chip
                // vanishes and the glyph floats on nothing. This token is the
                // one tonal step above the canvas in both schemes, which is
                // what the chip is meant to be.
                color: soma.surfaceRaised,
                shape: BoxShape.circle,
              ),
              child: Icon(widget.doc.icon, size: 18, color: soma.textSlate),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(widget.doc.label, style: context.text.label),
                  const SizedBox(height: 2),
                  Text(widget.doc.hint, style: context.text.caption),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
