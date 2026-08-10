import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/providers/providers.dart';
import '../../../core/theme/palette.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/error_snack.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../support/domain/legal_content.dart';

/// Horizontal gutter for the document and the bar beneath it.
///
/// 26 is the onboarding family's gutter (welcome / phone / otp) and what a phone
/// gets. Anything wider puts the extra into the margins rather than the line: on
/// a 900dp tablet the terms ran to about 104 characters a line against a
/// comfortable band of 65–75, which is the large-screen version of the same
/// mistake the framed box used to make on a phone. 560dp is roughly 70
/// characters of Hanken Grotesk at 16dp.
/// Now [somaGutter], shared with the permission primers next door in the flow —
/// two consecutive onboarding screens disagreeing about their measure was
/// visible on any tablet.
double _gutter(BuildContext context) => somaGutter(context);

/// The status line under the document — the one that says where you are, or
/// that you have reached the end. Keyed so tests can read it without matching
/// the invisible reserve copies beside it (see [_ConsentBar]); the key is on the
/// switcher rather than the text, because the text's own key is what tells the
/// switcher when to cross.
const termsStatusLineKey = ValueKey<String>('terms-status-line');

/// Sign-up consent gate. A new account — and any account after [termsVersion]
/// is bumped — must scroll through the whole Terms of Service and tap agree
/// before it can go any further; the acceptance is then recorded on the
/// user's profile as the audit trail behind the liability terms.
///
/// Gated by [AuthState.needsTerms]: the router carries the session here first,
/// ahead of the name and permission steps, and once the user accepts it
/// carries them on to the next step. Like the name step, this screen does no
/// navigation of its own — accepting flips the state and the redirect follows.
///
/// Two properties this screen has to hold, and both were once broken:
///
/// **The gate has no bypass.** There used to be a green "Read to the end" chip
/// pinned over the fade that animated to the bottom of the document and, on
/// arrival, unlocked the agree button — 450ms, nothing read. It was the only
/// green thing on a screen whose real action was grey, so it was also the
/// obvious thing to tap. An acceptance record produced that way is weaker
/// evidence than no gate at all, because it manufactures the appearance of
/// informed consent. Reaching the end is now the only way to unlock, and the
/// affordances that replaced the chip ([Scrollbar.thumbVisibility] and the
/// section counter) report distance without offering to skip it. There is no
/// accessibility cost: TalkBack and switch access scroll the list by traversing
/// its children, which is reading, not skipping.
///
/// **Refusal is possible.** Consent that cannot be declined is not consent, and
/// this screen is exactly where that matters — it is also the screen an
/// existing user is thrown onto by a version bump, with their whole account
/// behind it. "Don't agree" signs out to `/welcome`, and system Back runs the
/// same path rather than dropping the user out of the app.
class TermsConsentScreen extends ConsumerStatefulWidget {
  const TermsConsentScreen({super.key});

  @override
  ConsumerState<TermsConsentScreen> createState() => _TermsConsentScreenState();
}

class _TermsConsentScreenState extends ConsumerState<TermsConsentScreen>
    with WidgetsBindingObserver {
  final _scroll = ScrollController();
  final _listKey = GlobalKey();

  /// One key per section heading. The "section n of N" readout is measured off
  /// the laid-out document rather than guessed from a scroll fraction, because
  /// the sections differ in length by an order of magnitude and a proportional
  /// guess would name the wrong one against the heading on screen.
  late final List<GlobalKey> _headingKeys = List.generate(
    termsOfService.sections.length,
    (_) => GlobalKey(),
  );

  /// The agree button stays disabled until the user has scrolled to the end of
  /// the document — the point of the gate is that they were shown all of it,
  /// not that they tapped past it.
  bool _reachedEnd = false;
  bool _busy = false;

  /// 1-based index of the section the reader is inside; 0 while they are still
  /// in the opening paragraph.
  int _section = 0;

  /// Held until the saved position has been restored, so the opening frame at
  /// offset 0 cannot overwrite a real saved position with "you read nothing".
  bool _restored = false;
  Timer? _saveDebounce;
  bool _sectionCheckPending = false;

  /// Resolved once, in [initState], because [dispose] still needs to flush the
  /// read position and `ref` is no longer usable by then.
  late final _progress = ref.read(termsProgressStorageProvider);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _scroll.addListener(_onScroll);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _evaluateFit();
      _restoreProgress();
    });
  }

  @override
  void dispose() {
    _saveDebounce?.cancel();
    _flush();
    WidgetsBinding.instance.removeObserver(this);
    _scroll.removeListener(_onScroll);
    _scroll.dispose();
    super.dispose();
  }

  /// A rotation or a change to the system font size re-lays out the document,
  /// so what "fits without scrolling" means has changed. Re-check rather than
  /// trusting the measurement taken on the first frame.
  @override
  void didChangeMetrics() => _scheduleFitCheck();

  @override
  void didChangeTextScaleFactor() => _scheduleFitCheck();

  /// Android can kill a backgrounded app without warning, and this is the last
  /// moment we are told about it. Flush synchronously-initiated rather than
  /// waiting on the debounce timer that will never fire.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      _saveDebounce?.cancel();
      _flush();
    }
  }

  void _scheduleFitCheck() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _evaluateFit();
      _updateSection();
    });
  }

  /// Defers the section read to after the frame, and coalesces the burst of
  /// scroll callbacks into one check per frame.
  ///
  /// This has to run post-layout. A scroll listener fires while the position is
  /// still settling, before the frame that repaints the document at the new
  /// offset, so a heading's `localToGlobal` there still answers for where the
  /// reader *was* — which read as "the counter never moves off section 0".
  void _scheduleSectionUpdate() {
    if (_sectionCheckPending) return;
    _sectionCheckPending = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _sectionCheckPending = false;
      _updateSection();
    });
  }

  void _evaluateFit() {
    if (!mounted || !_scroll.hasClients) return;
    // A document short enough to fit without scrolling is already fully shown,
    // so unlock once we can measure it. One-way: a later re-measure can open
    // the gate but never close one the reader has legitimately reached.
    if (!_reachedEnd && _scroll.position.maxScrollExtent <= 0) {
      setState(() => _reachedEnd = true);
    }
  }

  void _onScroll() {
    if (!_scroll.hasClients) return;
    final pos = _scroll.position;
    // A small slack so a fling that stops a pixel short still counts.
    if (!_reachedEnd && pos.pixels >= pos.maxScrollExtent - 24) {
      setState(() => _reachedEnd = true);
      // A sighted reader watches the button turn green. Nothing told TalkBack:
      // the gate opened in silence and the only way to find out was to go
      // hunting for the button and test whether it had woken up. Announced
      // rather than made a live region, because the status line also ticks
      // through nineteen section numbers that nobody needs read aloud.
      SemanticsService.sendAnnouncement(
        View.of(context),
        'End of terms. You can agree now.',
        Directionality.of(context),
      );
    }
    _scheduleSectionUpdate();
    _scheduleSave();
  }

  /// Finds the section the top of the viewport is currently inside.
  ///
  /// The document is laid out whole (see [build]), so every heading key has a
  /// render object: the loop walks them in document order and takes the last
  /// heading resting at or above the top of the viewport. The null guards still
  /// earn their keep — before the first frame the keys have no render object
  /// yet — and if nothing resolves the last known section stands rather than
  /// flickering back to the top.
  void _updateSection() {
    if (!mounted || !_scroll.hasClients) return;
    final list = _listKey.currentContext?.findRenderObject() as RenderBox?;
    if (list == null || !list.hasSize) return;
    final top = list.localToGlobal(Offset.zero).dy;

    var found = _scroll.position.pixels <= 0 ? 0 : _section;
    for (var i = 0; i < _headingKeys.length; i++) {
      final box =
          _headingKeys[i].currentContext?.findRenderObject() as RenderBox?;
      if (box == null || !box.hasSize) continue;
      // +1 of slack so a heading resting exactly on the edge counts as entered.
      if (box.localToGlobal(Offset.zero).dy <= top + 1) {
        found = i + 1;
      } else {
        found = i;
        break;
      }
    }
    if (found != _section) setState(() => _section = found);
  }

  Future<void> _restoreProgress() async {
    double? fraction;
    try {
      fraction = await _progress.read(termsVersion);
    } catch (_) {
      // A storage read that fails costs the resume and nothing else; the
      // reader starts at the top, which is the old behaviour.
    }
    if (!mounted) return;
    if (fraction != null && fraction > 0 && _scroll.hasClients) {
      final max = _scroll.position.maxScrollExtent;
      // Restoring a fraction rather than a pixel offset is what keeps this
      // honest across a font-size change: 45% read stays 45% read instead of
      // clamping to the bottom of a shorter layout and opening the gate.
      if (max > 0) _scroll.jumpTo(fraction * max);
    }
    _restored = true;
    _scheduleSectionUpdate();
  }

  void _scheduleSave() {
    if (!_restored) return;
    // Secure storage writes are encrypted round-trips; one per scroll frame
    // would be pointless work on the phones this app targets.
    _saveDebounce?.cancel();
    _saveDebounce = Timer(const Duration(milliseconds: 800), _flush);
  }

  void _flush() {
    if (!_restored || !_scroll.hasClients) return;
    final max = _scroll.position.maxScrollExtent;
    if (max <= 0) return;
    final fraction = (_scroll.position.pixels / max).clamp(0.0, 1.0);
    // Fire and forget: the read position is a convenience, and nothing on this
    // screen should wait on it or fail because of it.
    _progress.write(termsVersion, fraction).catchError((_) {});
  }

  Future<bool> _confirm({
    required String title,
    required String message,
    required String confirmLabel,
  }) async {
    final result = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: context.soma.surface,
        title: Text(title, style: context.text.h3),
        content: Text(message, style: context.text.body),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(
              'Keep reading',
              style: context.text.labelBold
                  .copyWith(color: context.soma.textSecondary),
            ),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(
              confirmLabel,
              style:
                  context.text.labelBold.copyWith(color: context.soma.primary),
            ),
          ),
        ],
      ),
    );
    return result ?? false;
  }

  /// The way out. Names the consequence before acting on it, and says the door
  /// is still open — a user who declines today has an account they can come
  /// back to, which is worth saying out loud at the moment they're deciding.
  Future<void> _decline() async {
    if (_busy) return;
    final ok = await _confirm(
      title: 'Don’t agree to the terms?',
      message: 'You can’t use OkadaDrop without accepting them, so we’ll sign '
          'you out. Your account stays as it is — sign back in and accept '
          'whenever you’re ready.',
      confirmLabel: 'Sign out',
    );
    if (!ok || !mounted) return;
    try {
      // Clears the session; the router redirect carries them to /welcome.
      await ref.read(authControllerProvider.notifier).logout();
    } catch (error) {
      if (mounted) showErrorSnack(context, error, onRetry: _decline);
    }
  }

  Future<void> _accept() async {
    // Guards the snackbar's Retry as well as the button, which is already
    // disabled while busy.
    if (_busy) return;
    setState(() => _busy = true);
    try {
      await ref.read(authControllerProvider.notifier).acceptTerms();
      // The saved read position has done its job and would only outlive its
      // meaning on the device.
      unawaited(_progress.clear().catchError((_) {}));
      // No navigation here — recording the acceptance flips
      // [AuthState.needsTerms] and the router redirect carries the session on.
    } catch (error) {
      if (mounted) showErrorSnack(context, error, onRetry: _accept);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// The one line under the document, carrying whichever of three things is
  /// true right now: where you are, that you're done, or what happens next.
  ///
  /// The accepted-state sentence used to name the mechanism as well as the
  /// terms — "By tapping "I agree" you accept the Terms of Service dated…" —
  /// which the button directly below already says. Cutting that half is worth
  /// it on its own, and it keeps the reserved height in [_statusVariants]
  /// smaller.
  static String _statusFor({required bool reachedEnd, required int section}) {
    if (reachedEnd) {
      return 'You’re accepting the terms dated '
          '${termsOfService.updated.replaceFirst('Last updated: ', '')}.';
    }
    if (section == 0) return 'Scroll to the end of the terms to continue.';
    return 'Section $section of ${termsOfService.sections.length} — keep '
        'scrolling to continue.';
  }

  String _statusLine() =>
      _statusFor(reachedEnd: _reachedEnd, section: _section);

  /// Every shape the status line can take, at its longest.
  ///
  /// The bar sizes itself to this line and the reading area is whatever is
  /// left, so a state that wraps to one more line than the last shortens the
  /// document's viewport underneath the reader — the page moving at the moment
  /// they are looking for the button. Matching the sentences by length is not
  /// enough: at 200% system font the column is around 23 characters and the
  /// three break differently ("Section 12 of 19 —" / "keep scrolling to" /
  /// "continue." is three lines where the opening state is two). Reserving the
  /// tallest of them holds at any scale, and is generated from the same
  /// function that renders the real one so the two cannot drift.
  static final List<String> _statusVariants = [
    _statusFor(reachedEnd: false, section: 0),
    _statusFor(reachedEnd: false, section: termsOfService.sections.length),
    _statusFor(reachedEnd: true, section: 0),
  ];


  @override
  Widget build(BuildContext context) {
    final doc = termsOfService;
    return PopScope(
      // System Back used to drop the user out of the app, because this route is
      // the whole stack. android.md is explicit that Back must always work and
      // must never trap; routing it to the decline dialog makes it do the one
      // thing a user pressing Back on a consent screen actually means.
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _decline();
      },
      child: Scaffold(
        body: SafeArea(
          child: Column(
            children: [
              // The terms are the page, not a widget on it.
              //
              // They used to sit in a bordered, tinted, rounded box inset inside
              // the screen's own gutter. Two insets meant 88dp of horizontal
              // chrome on a 360dp phone, leaving a 272dp column — about 34
              // characters a line, half the readable minimum, for the longest
              // and most consequential read in the app. The box also held the
              // document to 63% of the screen height while the heading and
              // lead-in above it stayed fixed on screen long after they had been
              // read. Nothing else was on the screen for the box to distinguish
              // the document *from*, so it was decoration charged to the reader.
              //
              // Flat on the page the gutter is the app's onboarding gutter (26,
              // as on welcome / phone / otp), the column is 308dp, and the body
              // picks up contrast for free: textSecondary is 5.06:1 on surface
              // against 4.58:1 on the bgSofter fill the box used.
              Expanded(
                child: Scrollbar(
                  controller: _scroll,
                  // Always visible, not just mid-drag. It is the only continuous
                  // signal of how much document is left, and a reader who has
                  // stopped to read is exactly the person who wants to know.
                  thumbVisibility: true,
                  // The whole document is laid out at once rather than built
                  // lazily as it scrolls into view. A lazy list only measures
                  // the children near the viewport and *estimates* the height of
                  // the rest from their running average — and these sections
                  // differ in length by an order of magnitude, so that estimate
                  // lurched every time a long one scrolled past. The scrollbar
                  // thumb is sized and placed from that total, so it resized and
                  // hopped a few pixels a frame: the jitter. A finite legal
                  // document is cheap to lay out whole, and doing so gives the
                  // thumb one exact, stable extent to ride.
                  child: SingleChildScrollView(
                    key: _listKey,
                    controller: _scroll,
                    // Every vertical value on this screen is a step of the
                    // SomaSpacing ladder — 6, 10, 14, 18, 32.
                    padding: EdgeInsets.fromLTRB(
                      _gutter(context),
                      18,
                      _gutter(context),
                      32,
                    ),
                    child: Column(
                      // The children filled the width for free inside the old
                      // ListView; a Column centres by default, so stretch keeps
                      // the paragraphs and headings full-width as before.
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        // The title and lead-in scroll away with the document
                        // rather than holding a fixed band of the screen. That is
                        // a large top app bar that fully collapses, without the
                        // 64dp a real one would keep for a screen that has no
                        // navigation and no actions to put in it — and it is what
                        // stopped a 360x800 phone overflowing by 728px at 200%
                        // system font size, where every fixed part grew at once.
                        Text('Before you start', style: context.text.h1),
                        const SizedBox(height: 18),
                        // The screen's own voice, before the contract's.
                        //
                        // PRODUCT.md asks for plain, human language and names
                        // first-time and mixed-literacy users; this is the screen
                        // where the app was answering both with 1,421 words of
                        // "indemnify and hold harmless". Three facts decide
                        // whether a sender is comfortable handing over a parcel —
                        // who carries it, who pays if it is lost, and what not to
                        // send — and all three were reachable only by reading a
                        // contract to the end.
                        //
                        // It also removes a repetition: the paragraph that used to
                        // sit here said the terms "set out who is responsible when
                        // a delivery goes wrong", and `doc.intro` says the same
                        // thing a few lines below in the document's own words.
                        Text('The short version', style: context.text.titleM),
                        const SizedBox(height: 12),
                        const _SummaryPoint(
                          'We connect you with independent riders. We don’t carry '
                          'your package ourselves.',
                        ),
                        const _SummaryPoint(
                          'If a package is lost or damaged, the rider who took the '
                          'job is responsible. What you can claim from OkadaDrop '
                          'for a delivery is limited to the fare you paid.',
                        ),
                        const _SummaryPoint(
                          'So don’t send anything you couldn’t bear to lose.',
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'This is a summary, not the agreement. The full terms '
                          'are below — read them and agree at the bottom.',
                          style: context.text.caption,
                        ),
                        const SizedBox(height: 32),
                        // The document's own title, one step above its section
                        // headings so the three levels on this screen actually
                        // cascade: 27 (screen) → 21 (document) → 18 (section) →
                        // 16 (body) → 13 (caption). Five sizes, ratios 1.29 /
                        // 1.17 / 1.125 / 1.23 — a real scale, where the ramp's
                        // 18/17/16/15/14 band is 1.06 apart and carries none.
                        Text(doc.title, style: context.text.h2),
                        const SizedBox(height: 6),
                        Text(doc.updated, style: context.text.caption),
                        const SizedBox(height: 18),
                        Text(doc.intro, style: context.text.body),
                        // 32 above a heading against 10 below it. The old pair was
                        // 22 and 8 — a section break narrower than the 24dp body
                        // line box, which left every heading floating between two
                        // paragraphs owning neither.
                        //
                        // The headings were `labelBold` (14/w700): two pixels
                        // *smaller* than the 16dp body they head. In a 19-section
                        // document the headings are the whole navigation system —
                        // how a reader finds "Limitation of liability" again and
                        // gauges what is left — and below body size they stopped
                        // reading as structure and became bold sentences. h3 puts
                        // them at 18/w800/ink: larger, heavier and darker than the
                        // body, three dimensions rather than a losing one.
                        // `labelBold`'s fifty other uses are all short form labels
                        // ("Package size", "Fare"), which is what it is for.
                        for (final (i, section) in doc.sections.indexed) ...[
                          const SizedBox(height: 32),
                          Text(
                            section.heading,
                            key: _headingKeys[i],
                            style: context.text.h3,
                          ),
                          const SizedBox(height: 10),
                          Text(section.body, style: context.text.body),
                        ],
                        const SizedBox(height: 32),
                        // A tiny anchor line so reaching the true bottom is
                        // unambiguous once the last section has been read.
                        Text(
                          '— End of terms —',
                          style: context.text.caption,
                          textAlign: TextAlign.center,
                        ),
                        const SizedBox(height: 18),
                        // The other document the user is agreeing to by opening an
                        // account, and the screen never mentioned it. Here rather
                        // than in the bar because this is where a reader arrives
                        // immediately before deciding, and the bar has no room to
                        // spare. `/legal/privacy` is a public route precisely so
                        // it stays reachable from behind this gate.
                        Center(
                          child: TextButton(
                            onPressed: () => context.push('/legal/privacy'),
                            style: TextButton.styleFrom(
                              minimumSize: const Size(88, 48),
                              foregroundColor: context.soma.primary,
                            ),
                            child: Text(
                              'Read our Privacy Policy',
                              style: context.text.label
                                  .copyWith(color: context.soma.primary),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              _ConsentBar(
                status: _statusLine(),
                statusVariants: _statusVariants,
                reachedEnd: _reachedEnd,
                busy: _busy,
                onAccept: _reachedEnd ? _accept : null,
                onDecline: _decline,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// One point of the plain-language summary.
///
/// A hanging indent rather than a bullet glyph inside the paragraph, so the
/// second and third lines of a wrapped point align with the first word instead
/// of sliding back under the dot.
class _SummaryPoint extends StatelessWidget {
  const _SummaryPoint(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    final style = context.text.body;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Decoration, not content: TalkBack announcing "bullet" before each
          // of three points is noise the sighted reading doesn't have.
          ExcludeSemantics(child: Text('•', style: style)),
          const SizedBox(width: 10),
          Expanded(child: Text(text, style: style)),
        ],
      ),
    );
  }
}

/// The decision, held out of the document's way.
///
/// A hairline over a surface fill, which is how the rest of this flat system
/// bounds a bar — the bottom nav's top edge is the same object. It replaces the
/// old bottom fade: an opaque edge with a rule above it says "the text carries
/// on up there" more plainly than a gradient did, and that fade was the last
/// remnant of the scroll cue whose chip used to skip the whole document.
class _ConsentBar extends StatelessWidget {
  const _ConsentBar({
    required this.status,
    required this.statusVariants,
    required this.reachedEnd,
    required this.busy,
    required this.onAccept,
    required this.onDecline,
  });

  final String status;

  /// Every sentence [status] could be, laid out but never painted, so the bar
  /// reserves one height for all of them.
  final List<String> statusVariants;

  /// Drives the status line's crossfade. Not derived from [status]: the section
  /// counter changes far more often and should not animate.
  final bool reachedEnd;

  final bool busy;

  /// Null until the reader has reached the end of the terms.
  final VoidCallback? onAccept;
  final VoidCallback onDecline;

  TextStyle _statusStyle(BuildContext context) =>
      context.text.caption.copyWith(color: context.soma.textSecondary);

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: context.soma.surface,
        border: Border(top: BorderSide(color: context.soma.divider)),
      ),
      child: Padding(
        // The same gutter as the document above it, so the button lines up with
        // the text it follows instead of running the width of a tablet.
        padding: EdgeInsets.fromLTRB(_gutter(context), 14, _gutter(context), 10),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Held at secondary in both states. This line used to drop to muted
            // once the gate opened, which made the sentence that actually binds
            // the user the quietest text on the screen. And `caption`, not
            // `small`: at 12dp this was the smallest text in the ramp carrying
            // the one instruction that unblocks the screen.
            Stack(
              children: [
                for (final variant in statusVariants)
                  Visibility(
                    visible: false,
                    maintainSize: true,
                    maintainAnimation: true,
                    maintainState: true,
                    child: Text(variant, style: _statusStyle(context)),
                  ),
                // The reserve copies above are laid out but never painted, and
                // `Visibility` keeps them out of the semantics tree, so this is
                // the only one a reader or a screen reader ever meets.
                //
                // Keyed on `reachedEnd`, not on the sentence: ticking from
                // "Section 11" to "Section 12" is incidental and swaps in place,
                // while opening the gate is the screen's one real state change
                // and crosses. Animating both would mean nineteen crossfades on
                // the way down, which is how motion stops meaning anything.
                AnimatedSwitcher(
                  key: termsStatusLineKey,
                  duration: MediaQuery.disableAnimationsOf(context)
                      ? Duration.zero
                      : const Duration(milliseconds: 240),
                  child: Text(
                    status,
                    key: ValueKey<bool>(reachedEnd),
                    style: _statusStyle(context),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            PrimaryButton(
              label: 'I agree — continue',
              trailingArrow: true,
              busy: busy,
              onPressed: onAccept,
            ),
            const SizedBox(height: 6),
            // Deliberately quiet and deliberately present. It is not the action
            // we want, but it is the one that makes the other a choice rather
            // than a toll gate.
            Center(
              child: TextButton(
                onPressed: busy ? null : onDecline,
                style: TextButton.styleFrom(
                  // 48dp of height whatever the label does, per Material's
                  // touch-target floor.
                  minimumSize: const Size(88, 48),
                  foregroundColor: context.soma.textSecondary,
                ),
                child: Text(
                  'I don’t agree',
                  style: context.text.labelBold
                      .copyWith(color: context.soma.textSecondary),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
