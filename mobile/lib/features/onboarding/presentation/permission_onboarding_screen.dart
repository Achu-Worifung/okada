import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:permission_handler/permission_handler.dart';

import '../../../core/permissions/app_permissions.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../auth/presentation/auth_controller.dart';
import '../../../core/theme/palette.dart';

/// One-time onboarding shown right after sign-up. Primes the user for the two
/// permissions the app relies on — location (to find nearby riders and set the
/// pickup point) and notifications (delivery updates) — then triggers the OS
/// prompts. Gated by [AuthState.needsOnboarding]; runs once per device.
///
/// The screen is built around reading the answer. It used to fire
/// `permission.request()`, discard the result and advance, which meant it could
/// not tell "granted" from "denied" from "the OS showed no dialog at all" —
/// and Android shows no dialog once a permission is blocked, so the primary
/// button was, for a repeat user, a control that did nothing while the screen
/// declared success. Every state below exists because the user can actually
/// end up in it.
class PermissionOnboardingScreen extends ConsumerStatefulWidget {
  const PermissionOnboardingScreen({super.key});

  @override
  ConsumerState<PermissionOnboardingScreen> createState() =>
      _PermissionOnboardingScreenState();
}

class _PermissionOnboardingScreenState
    extends ConsumerState<PermissionOnboardingScreen>
    with WidgetsBindingObserver {
  /// Titles name the benefit, buttons name the action. Both steps follow the
  /// same grammar in both slots, which is what the previous pair ("Turn on
  /// location" over "Enable location"; "Stay in the loop" over "Turn on
  /// notifications") didn't: one step instructed and one used an idiom, and
  /// the two buttons used different verbs for the same act.
  static const _steps = <_PermStep>[
    _PermStep(
      asset: 'lib/assets/location',
      title: 'Find riders near you',
      body:
          'We use your location to set your pickup point and match you with the '
          'closest riders — so your package moves the moment you book.',
      deniedBody:
          'Without location you will have to type your pickup address every '
          'time, and we cannot show you the riders closest to you.',
      blockedBody:
          'Location is switched off for OkadaDrop in your phone settings. Turn '
          'it on there and we will set your pickup point for you.',
      grantedTitle: 'Location is on',
      grantedBody:
          'We will set your pickup point from where you are standing when you '
          'book.',
      allowLabel: 'Turn on location',
      permission: Permission.location,
    ),
    _PermStep(
      asset: 'lib/assets/notification',
      title: 'Know when your package moves',
      body:
          'Get notified the instant a rider accepts, arrives for pickup, and '
          'drops off — no need to keep the app open.',
      deniedBody:
          'Without notifications you will only see updates while OkadaDrop is '
          'open on your screen. You can switch them on later in Account.',
      blockedBody:
          'Notifications are switched off for OkadaDrop in your phone settings. '
          'Turn them on there to get delivery updates.',
      grantedTitle: 'Notifications are on',
      grantedBody:
          'We will tell you when a rider accepts, arrives, and drops off.',
      allowLabel: 'Turn on notifications',
      permission: Permission.notification,
    ),
  ];

  /// Steps the user cleared before this screen: terms, then their name. The
  /// progress bar counts the whole sign-up, not just this screen — starting a
  /// fresh "1 of 2" here told someone already two screens deep that they were
  /// at the beginning.
  static const _priorSteps = 2;

  /// How long a granted step holds before advancing. Long enough to read three
  /// words and see the bar fill, short enough not to feel like a wait. This is
  /// a dwell, not an animation, so it survives "Remove animations": the
  /// confirmation is information, and the setting turns off motion, not facts.
  static const _confirmDwell = Duration(milliseconds: 900);

  /// Null until the initial status check resolves which step to open on.
  int? _step;
  PermissionState? _outcome;
  bool _busy = false;

  /// Onboarding completes exactly once. Without this, a user who taps
  /// "Continue" during the confirmation dwell finishes the flow, and the dwell's
  /// own timer then fires behind them into a second `completeOnboarding` and a
  /// second `go('/home')`.
  bool _finishing = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _resolveFirstUnmetStep();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// Coming back from the system settings app is the one moment a blocked
  /// permission can silently become granted, and nothing else would tell us.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed) return;
    if (_outcome != PermissionState.blocked || _step == null) return;
    _recheckAfterSettings();
  }

  Future<void> _recheckAfterSettings() async {
    final index = _step;
    if (index == null) return;
    final result =
        await ref.read(appPermissionsProvider).status(_steps[index].permission);
    if (!mounted || result != PermissionState.granted) return;
    await _onGranted(index);
  }

  /// Open on the first permission we don't already hold. A reinstall, or a user
  /// who granted location to an earlier session, should not be shown a primer
  /// for something that is already on — where the button would raise no dialog
  /// and appear broken.
  Future<void> _resolveFirstUnmetStep() async {
    final permissions = ref.read(appPermissionsProvider);
    var index = 0;
    while (index < _steps.length) {
      final state = await permissions.status(_steps[index].permission);
      if (state != PermissionState.granted) break;
      index++;
    }
    if (!mounted) return;
    if (index >= _steps.length) {
      await _finish();
      return;
    }
    setState(() => _step = index);
  }

  Future<void> _allow() async {
    final index = _step;
    if (index == null || _busy) return;
    final permissions = ref.read(appPermissionsProvider);

    // Blocked means asking again raises nothing. The button says "Open
    // settings" in that state, and this is what it does.
    if (_outcome == PermissionState.blocked) {
      await permissions.openSettings();
      return;
    }

    setState(() => _busy = true);
    final result = await permissions.request(_steps[index].permission);
    if (!mounted) return;
    setState(() => _busy = false);

    switch (result) {
      case PermissionState.granted:
        await _onGranted(index);
      case PermissionState.denied:
      case PermissionState.blocked:
        // Stay put and say what it costs. The user made a choice; the screen's
        // job now is to make sure it was an informed one, not to nag.
        setState(() => _outcome = result);
      case PermissionState.unavailable:
        // No such permission on this platform (web). Nothing to explain and
        // nothing to fix — carry on, as LocationService and PushService do.
        await _advance();
    }
  }

  Future<void> _onGranted(int index) async {
    setState(() => _outcome = PermissionState.granted);

    // Push registration waits for this. `syncToken` no longer prompts, so it is
    // safe to call the moment the permission actually lands — and calling it
    // here is what replaces the sign-in-time request that used to race this
    // screen by two full screens.
    if (_steps[index].permission == Permission.notification) {
      unawaited(ref.read(pushServiceProvider).syncToken());
    }

    await Future<void>.delayed(_confirmDwell);
    if (!mounted || _step != index) return;
    await _advance();
  }

  Future<void> _advance() async {
    final index = _step;
    if (index == null) return;
    if (index < _steps.length - 1) {
      setState(() {
        _step = index + 1;
        _outcome = null;
      });
      return;
    }
    await _finish();
  }

  Future<void> _finish() async {
    if (_finishing) return;
    _finishing = true;
    await ref.read(authControllerProvider.notifier).completeOnboarding();
    if (mounted) context.go('/home');
  }

  /// The quiet line above the title. Present on both steps at the same height,
  /// so the block below it doesn't jump as the user advances — the greeting
  /// used to be glued into the h1 with a newline on step one only, which moved
  /// the illustration and the button between steps.
  String _leadFor(int index) {
    if (index != 0) return 'One more thing.';
    final name = ref.watch(authControllerProvider).user?.name?.trim();
    if (name == null || name.isEmpty) return 'Welcome to OkadaDrop.';
    return 'Great to meet you, ${name.split(RegExp(r'\s+')).first}.';
  }

  @override
  Widget build(BuildContext context) {
    final index = _step;
    final gutter = somaGutter(context);

    // Until the status check resolves, render the chrome only. It is a frame or
    // two, and it beats opening on a step we are about to skip and animating
    // the skip.
    if (index == null) {
      return Scaffold(
        body: SafeArea(
          child: Padding(
            padding: EdgeInsets.fromLTRB(gutter, 12, gutter, 26),
            child: _StepProgress(
              total: _steps.length + _priorSteps,
              active: _priorSteps,
            ),
          ),
        ),
      );
    }

    final step = _steps[index];
    final outcome = _outcome;
    final granted = outcome == PermissionState.granted;
    final blocked = outcome == PermissionState.blocked;
    final reduceMotion = MediaQuery.disableAnimationsOf(context);

    // The illustration yields space as system type grows. At 200% font size a
    // fixed 240 would hold its whole footprint while every line of text
    // doubled, pushing the reading and the action off a small screen.
    final scale = MediaQuery.textScalerOf(context).scale(16) / 16;
    final imageHeight = (240 / scale).clamp(120.0, 240.0);

    return PopScope(
      // Android's Back must work here. `canPop` false on step two hands Back to
      // [onPopInvokedWithResult], which walks back through the primers; on step
      // one it pops normally, which lands where the router decides.
      canPop: index == 0,
      onPopInvokedWithResult: (didPop, _) {
        if (didPop || !mounted) return;
        setState(() {
          _step = index - 1;
          _outcome = null;
        });
      },
      child: Scaffold(
        body: SafeArea(
          child: LayoutBuilder(
            builder: (context, constraints) => SingleChildScrollView(
              child: ConstrainedBox(
                constraints: BoxConstraints(minHeight: constraints.maxHeight),
                child: IntrinsicHeight(
                  child: Padding(
                    padding: EdgeInsets.fromLTRB(gutter, 12, gutter, 26),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        _StepProgress(
                          total: _steps.length + _priorSteps,
                          active: _priorSteps + index,
                        ),
                        const Spacer(),
                        // Shared-axis X between steps: the outgoing step leaves
                        // to the left, the incoming arrives from the right, so
                        // advancing reads as forward motion rather than a cut.
                        // Within a step the copy only crossfades — a changed
                        // explanation is not a new screen.
                        _StepTransition(
                          stepKey: index,
                          reduceMotion: reduceMotion,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Center(
                                child: _Illustration(
                                  asset: step.asset,
                                  height: imageHeight,
                                ),
                              ),
                              const SizedBox(height: 32),
                              Text(
                                _leadFor(index),
                                style: context.text.body,
                              ),
                              const SizedBox(height: 6),
                              _TitleLine(
                                text: granted ? step.grantedTitle : step.title,
                                confirmed: granted,
                                reduceMotion: reduceMotion,
                              ),
                              const SizedBox(height: 12),
                              _BodyCopy(
                                text: step.bodyFor(outcome),
                                reduceMotion: reduceMotion,
                              ),
                            ],
                          ),
                        ),
                        const Spacer(),
                        // Granted keeps a live button rather than an inert one.
                        // The step auto-advances after the dwell, but a user who
                        // has read the confirmation should not have to watch it
                        // — and a greyed-out control at the moment something
                        // just succeeded reads as a failure.
                        PrimaryButton(
                          label: granted
                              ? 'Continue'
                              : blocked
                                  ? 'Open settings'
                                  : step.allowLabel,
                          trailingArrow: granted,
                          busy: _busy,
                          onPressed: granted ? _advance : _allow,
                        ),
                        SizedBox(height: granted ? 0 : 4),
                        // The way out sits with the way forward, in the same
                        // thumb reach as the primary. It used to be pinned to
                        // the top-right corner: the one control a one-handed
                        // user could not reach, on the screen most likely to be
                        // opened one-handed.
                        AnimatedSize(
                          duration: Duration(milliseconds: reduceMotion ? 0 : 200),
                          curve: _easeOutQuart,
                          alignment: Alignment.topCenter,
                          child: granted
                              ? const SizedBox(width: double.infinity)
                              : SizedBox(
                                  width: double.infinity,
                                  child: TextButton(
                                    onPressed: _busy ? null : _advance,
                                    child: Text(
                                      outcome == null
                                          ? 'Not now'
                                          : 'Continue anyway',
                                      style: context.text.label.copyWith(
                                        color: context.soma.textSecondary,
                                      ),
                                    ),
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

const _easeOutQuart = Cubic(0.25, 1, 0.5, 1);

class _PermStep {
  const _PermStep({
    required this.asset,
    required this.title,
    required this.body,
    required this.deniedBody,
    required this.blockedBody,
    required this.grantedTitle,
    required this.grantedBody,
    required this.allowLabel,
    required this.permission,
  });

  /// Path without the scheme suffix or extension — see [_Illustration].
  final String asset;
  final String title;
  final String body;
  final String deniedBody;
  final String blockedBody;
  final String grantedTitle;
  final String grantedBody;
  final String allowLabel;
  final Permission permission;

  /// The explanation that fits what the OS just said. Declining swaps the pitch
  /// for the consequence — not as a scold, but because a user who turned this
  /// down deserves to know what changes before they walk away from it.
  String bodyFor(PermissionState? outcome) => switch (outcome) {
        PermissionState.granted => grantedBody,
        PermissionState.denied => deniedBody,
        PermissionState.blocked => blockedBody,
        _ => body,
      };
}

/// Shared-axis X between steps. Keyed on the step index, so a copy change
/// inside a step passes straight through without sliding.
class _StepTransition extends StatelessWidget {
  const _StepTransition({
    required this.stepKey,
    required this.reduceMotion,
    required this.child,
  });

  final int stepKey;
  final bool reduceMotion;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return AnimatedSwitcher(
      duration: Duration(milliseconds: reduceMotion ? 0 : 240),
      switchInCurve: _easeOutQuart,
      switchOutCurve: Curves.easeInCubic,
      // Reduced motion still crosses, it just doesn't travel: the two steps
      // look alike enough that an instant cut reads as nothing having happened.
      transitionBuilder: (child, animation) => FadeTransition(
        opacity: animation,
        child: reduceMotion
            ? child
            : SlideTransition(
                position: Tween<Offset>(
                  begin: const Offset(0.12, 0),
                  end: Offset.zero,
                ).animate(animation),
                child: child,
              ),
      ),
      layoutBuilder: (current, previous) => Stack(
        alignment: Alignment.topLeft,
        children: [...previous, if (current != null) current],
      ),
      child: KeyedSubtree(key: ValueKey(stepKey), child: child),
    );
  }
}

/// The screen title, with a green check once the permission lands.
///
/// The check is the point: DESIGN.md spends Signal Green on "go / active /
/// live", and a permission we now hold is exactly that. It is also why the
/// confirmation is not colour alone — the title text itself changes to say so.
class _TitleLine extends StatelessWidget {
  const _TitleLine({
    required this.text,
    required this.confirmed,
    required this.reduceMotion,
  });

  final String text;
  final bool confirmed;
  final bool reduceMotion;

  @override
  Widget build(BuildContext context) {
    return AnimatedSwitcher(
      duration: Duration(milliseconds: reduceMotion ? 0 : 220),
      switchInCurve: _easeOutQuart,
      child: Row(
        key: ValueKey(text),
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (confirmed) ...[
            Padding(
              // Optical alignment with the h1's cap height rather than its box.
              padding: const EdgeInsets.only(top: 3, right: 8),
              child: Icon(
                Icons.check_circle,
                size: 24,
                color: context.soma.primary,
              ),
            ),
          ],
          Expanded(child: Text(text, style: context.text.h1)),
        ],
      ),
    );
  }
}

/// The explanation under the title, crossfading as the state changes.
class _BodyCopy extends StatelessWidget {
  const _BodyCopy({required this.text, required this.reduceMotion});

  final String text;
  final bool reduceMotion;

  @override
  Widget build(BuildContext context) {
    return AnimatedSize(
      duration: Duration(milliseconds: reduceMotion ? 0 : 220),
      curve: _easeOutQuart,
      alignment: Alignment.topCenter,
      child: AnimatedSwitcher(
        duration: Duration(milliseconds: reduceMotion ? 0 : 220),
        switchInCurve: _easeOutQuart,
        child: Text(
          text,
          key: ValueKey(text),
          style: context.text.body,
        ),
      ),
    );
  }
}

/// The illustration, in the active scheme's own colours.
///
/// There is one file per scheme rather than one file tinted at runtime, because
/// the art is two-colour: Ink for the structure, Signal Green for the accent,
/// and both ends of that pair move independently between schemes (the green
/// lifts to `#3DD98B` on near-black, the ink flips outright).
///
/// These replaced a pair of 155- and 121-frame animated WebPs, together 1.06 MB,
/// drawn on an **opaque white canvas** — on the dark scheme that was a white
/// block looping forever, the brightest thing on a near-black screen, which is
/// the same mistake DESIGN.md records against the map tiles. They also carried
/// their exporter's palette (a navy and a teal that are in neither scheme), and
/// a perpetual loop has no way to honour "Remove animations". The stills are
/// transparent, on-palette, still, and 85% smaller.
///
/// Decorative: the title and body carry the whole message, so it stays out of
/// the semantics tree rather than making a screen reader sit through a label,
/// and it degrades to empty space rather than a broken-image box.
class _Illustration extends StatelessWidget {
  const _Illustration({required this.asset, required this.height});

  final String asset;
  final double height;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    // Decode at the size we draw at, in device pixels. Without this the full
    // source bitmap is decoded into memory whatever size it is drawn.
    final ratio = MediaQuery.devicePixelRatioOf(context);
    return Image.asset(
      '${asset}_${dark ? 'dark' : 'light'}.webp',
      height: height,
      cacheHeight: (height * ratio).round(),
      fit: BoxFit.contain,
      excludeFromSemantics: true,
      errorBuilder: (_, __, ___) => SizedBox(height: height),
    );
  }
}

/// Sign-up progress: a filled bar per step cleared, muted for the rest.
class _StepProgress extends StatelessWidget {
  const _StepProgress({required this.total, required this.active});

  final int total;
  final int active;

  @override
  Widget build(BuildContext context) {
    final reduceMotion = MediaQuery.disableAnimationsOf(context);
    return Semantics(
      label: 'Step ${active + 1} of $total',
      excludeSemantics: true,
      child: Row(
        children: List.generate(total, (i) {
          return Expanded(
            child: Padding(
              padding: EdgeInsets.only(right: i == total - 1 ? 0 : 8),
              child: AnimatedContainer(
                duration: Duration(milliseconds: reduceMotion ? 0 : 280),
                curve: _easeOutQuart,
                height: 4,
                decoration: BoxDecoration(
                  color:
                      i <= active ? context.soma.primary : context.soma.border,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
            ),
          );
        }),
      ),
    );
  }
}
