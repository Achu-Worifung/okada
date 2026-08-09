import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/utils/gh_phone.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import 'auth_controller.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/error_snack.dart';
import '../../rider/presentation/rider_intent_controller.dart';

/// A Ghana local number is nine digits. The field accepts ten so someone can
/// type the trunk zero they see printed on their own SIM pack without the
/// input fighting them; [ghPhoneLocalDigits] drops it at the boundary.
const _maxLocalDigits = 10;

/// Screen 02 — phone number entry. Requests an OTP, then advances to verify.
class PhoneScreen extends ConsumerStatefulWidget {
  const PhoneScreen({super.key});

  @override
  ConsumerState<PhoneScreen> createState() => _PhoneScreenState();
}

class _PhoneScreenState extends ConsumerState<PhoneScreen> {
  final _controller = TextEditingController();
  bool _busy = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  /// The number in the shape the API wants.
  ///
  /// Through [ghPhoneToE164], not by pasting "+233" onto whatever is in the
  /// field. Ghanaians write their number with the trunk zero — "024 123 4567"
  /// is the form printed on business cards and SIM packs — and naive
  /// concatenation turned that into `+2330241234567`. That is 13 digits, so it
  /// passed the field's own length check *and* the backend's `^\+\d{8,15}$`,
  /// and went to the SMS provider as a number that does not exist. The user got
  /// a generic failure with a Retry button that resubmitted the same broken
  /// number forever. The normaliser has existed in `shared/utils/gh_phone.dart`
  /// since the booking flow needed it, with this exact case under test.
  String get _e164 => ghPhoneToE164(_controller.text);

  /// Exactly nine, not "at least nine". The old lower bound had no ceiling, so
  /// a trunk-zeroed ten-digit number and a mistyped twelve-digit one both read
  /// as valid.
  bool get _valid => ghPhoneLocalDigits(_controller.text).length == 9;

  /// True once the user has typed something that isn't yet a valid number, so we
  /// can explain the disabled button instead of leaving them guessing.
  bool get _typedButInvalid =>
      _controller.text.replaceAll(RegExp(r'\D'), '').isNotEmpty && !_valid;

  Future<void> _continue() async {
    if (_busy || !_valid) return;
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
    // Both welcome CTAs land here and are told apart only by the flag they
    // wrote on the way. Without reading it, someone who deliberately tapped
    // "Become a rider" met a generic sign-up screen with no trace of the
    // choice they had just made, and found out three screens later whether it
    // had stuck. Null means the read hasn't landed; sender is the safe default
    // and the router holds the splash for the case that matters.
    final rider = ref.watch(riderIntentProvider) ?? false;

    return Scaffold(
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: constraints.maxHeight),
              child: IntrinsicHeight(
                child: Padding(
                  // `somaGutter`, not a bare 26. The terms screen next door in
                  // this flow already moved: "two consecutive onboarding
                  // screens disagreeing about their measure was visible on any
                  // tablet". Phone and OTP were that disagreement.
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
                      // The task, not a greeting. "Welcome to OkadaDrop" spent
                      // the largest type on the screen saying what screen 01
                      // said thirty seconds earlier in bigger type, and left
                      // the actual instruction to the 16dp grey line below it.
                      Text(
                        rider ? 'Let’s get you riding' : 'What’s your number?',
                        style: context.text.h1,
                      ),
                      const SizedBox(height: SomaSpacing.sm),
                      Text(
                        rider
                            ? 'First, your number. We’ll text you a 6-digit '
                                  'code to sign you in.'
                            : 'Sign up or log in with the same number. We’ll '
                                  'text you a 6-digit code.',
                        style: context.text.body,
                      ),
                      const SizedBox(height: SomaSpacing.xl),
                      _PhoneField(
                        controller: _controller,
                        enabled: !_busy,
                        onChanged: () => setState(() {}),
                        onSubmitted: _continue,
                      ),
                      const SizedBox(height: SomaSpacing.md),
                      // Announced, not just recoloured. A sighted user watches
                      // this line change; TalkBack was told nothing, so a
                      // screen-reader user met a disabled Continue with no
                      // stated reason. `liveRegion` fires on the state flip and
                      // stays quiet while the same message holds.
                      Semantics(
                        liveRegion: _typedButInvalid,
                        child: Text(
                          _typedButInvalid
                              // "At least 9" described the bug: it invited the
                              // ten- and twelve-digit inputs that were being
                              // silently corrupted. A Ghana number is nine, and
                              // showing the shape beats naming the count.
                              ? 'That’s not a full Ghana number yet — '
                                    'it’s 9 digits, like 24 123 4567.'
                              : 'Standard SMS rates may apply.',
                          style: context.text.caption.copyWith(
                            color: _typedButInvalid
                                ? context.soma.danger
                                : null,
                          ),
                        ),
                      ),
                      // A floor under the slack, then the slack. `Spacer` alone
                      // has no minimum, and with `autofocus` the keyboard is up
                      // on arrival — so on a 320dp phone, and on any phone at
                      // ~150% font, it collapsed to zero and welded the CTA to
                      // the helper line. Same bug the welcome screen fixed and
                      // pinned; this screen and OTP never got the fix.
                      const SizedBox(height: SomaSpacing.xl),
                      const Spacer(),
                      PrimaryButton(
                        label: 'Continue',
                        trailingArrow: true,
                        busy: _busy,
                        onPressed: _valid ? _continue : null,
                      ),
                      // 18, not 16: the Signal Glow is offset 10 with a 22
                      // blur, so anything closer sits inside the app's only
                      // shadow. Welcome uses the same number for the same
                      // reason.
                      const SizedBox(height: SomaSpacing.lg),
                      const _LegalLine(),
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

/// The number field, prefix and all.
///
/// The "🇬🇭 +233" box used to be a separate bordered container beside the
/// field: a rounded rect with a 1.5px border at the shared field height, which
/// is every visual signal this system has for a control, wired to nothing. A
/// first-timer taps it, nothing happens, and now doubts the rest of the screen.
/// Ghana-only is a product decision, so the honest shape is a prefix inside the
/// one field — which also returns ~60dp to the number itself and removes the
/// two-box height-matching problem that needed an explicit pin.
class _PhoneField extends StatelessWidget {
  const _PhoneField({
    required this.controller,
    required this.enabled,
    required this.onChanged,
    required this.onSubmitted,
  });

  final TextEditingController controller;
  final bool enabled;
  final VoidCallback onChanged;
  final VoidCallback onSubmitted;

  @override
  Widget build(BuildContext context) {
    final soma = context.soma;
    return SizedBox(
      height: SomaSpacing.fieldHeight,
      // The field's only accessible name was its hint, so TalkBack announced
      // "24 123 4567, edit box" — no mention that it wants a phone number, and
      // none that +233 is being prepended from the glyphs beside it.
      //
      // [MergeSemantics], not a bare [Semantics] wrapper: the wrapper alone
      // leaves the label on a *parent* node while focus lands on the editable
      // one below it, so the announcement is unchanged and the fix is a no-op
      // you can't see. Merging folds the label into the field's own node.
      child: MergeSemantics(
        child: Semantics(
          label: 'Phone number, Ghana, country code plus 233',
          child: TextField(
            controller: controller,
            enabled: enabled,
            keyboardType: TextInputType.phone,
            autofocus: true,
            // Android can offer the number that is literally in the SIM. Without
            // this, Casey types nine digits one-handed on the street instead of
            // tapping once.
            autofillHints: const [
              AutofillHints.telephoneNumberDevice,
              AutofillHints.telephoneNumberNational,
            ],
            // The keyboard's action key did nothing, so the thumb had to travel
            // to a CTA that may be behind the keyboard.
            textInputAction: TextInputAction.done,
            onSubmitted: (_) => onSubmitted(),
            inputFormatters: const [_GhLocalNumberFormatter()],
            style: context.text.label,
            textAlignVertical: TextAlignVertical.center,
            onChanged: (_) => onChanged(),
            decoration: InputDecoration(
              hintText: '24 123 4567',
              contentPadding: const EdgeInsets.only(right: 16),
              prefixIcon: const _CountryPrefix(),
              prefixIconConstraints: const BoxConstraints(
                minWidth: 0,
                minHeight: 0,
              ),
              enabledBorder: _border(soma.border),
              disabledBorder: _border(soma.border),
              focusedBorder: _border(soma.primary),
            ),
          ),
        ),
      ),
    );
  }
}

/// The fixed part of the number, inside the field it belongs to.
///
/// Set in secondary rather than ink: the two halves are one phone number, and
/// the quieter prefix is what says which half you can edit.
class _CountryPrefix extends StatelessWidget {
  const _CountryPrefix();

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(left: 16, right: 10),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Kept for the first-time and mixed-literacy readers PRODUCT.md
          // names — it says "Ghana" faster than the digits do — but excluded
          // from semantics, because "flag of Ghana" ahead of the country code
          // is noise the sighted reading doesn't have.
          const ExcludeSemantics(
            child: Text('🇬🇭', style: TextStyle(fontSize: 18)),
          ),
          const SizedBox(width: SomaSpacing.xs),
          Text(
            '+233',
            style: context.text.label.copyWith(
              color: context.soma.textSecondary,
            ),
          ),
        ],
      ),
    );
  }
}

/// Keeps the field holding what a Ghana local number can be.
///
/// Three jobs the old `digitsOnly` filter didn't do: it tolerates a pasted
/// international number instead of flattening "+233 24 123 4567" into the
/// twelve digits "233241234567"; it caps the length, which nothing did; and it
/// leaves a typed trunk zero visible rather than swallowing the first
/// character the user types. Normalising to E.164 stays at the boundary, in
/// [ghPhoneToE164], so what you see is what you typed.
class _GhLocalNumberFormatter extends TextInputFormatter {
  const _GhLocalNumberFormatter();

  @override
  TextEditingValue formatEditUpdate(
    TextEditingValue oldValue,
    TextEditingValue newValue,
  ) {
    var digits = newValue.text.replaceAll(RegExp(r'\D'), '');
    // Same rule as ghPhoneLocalDigits: only treat a leading 233 as the country
    // code when there are more digits than a local number holds, because 23x
    // prefixes are themselves valid local numbers.
    if (digits.length > 9 && digits.startsWith('233')) {
      digits = digits.substring(3);
    }
    if (digits.length > _maxLocalDigits) {
      digits = digits.substring(0, _maxLocalDigits);
    }
    if (digits == newValue.text) return newValue;
    return TextEditingValue(
      text: digits,
      selection: TextSelection.collapsed(offset: digits.length),
    );
  }
}

/// The consent line under the CTA.
///
/// Both links used to be [TapGestureRecognizer] spans inside 12dp text — a hit
/// area around 16dp tall, separated by less than the 8dp Material asks for
/// between targets, on the one line that tells the user what they are agreeing
/// to. Mis-taps landed on Continue. The terms screen already solved this next
/// door with a 48dp [TextButton]; this is the same object.
class _LegalLine extends StatelessWidget {
  const _LegalLine();

  @override
  Widget build(BuildContext context) {
    // The `Center` is load-bearing, not habit: a bare `Wrap` in a
    // start-aligned Column sizes to its own content, so `WrapAlignment.center`
    // has nothing to centre within and the line drifts to the left edge under
    // a full-width button.
    return Center(
      child: Wrap(
        alignment: WrapAlignment.center,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          // `caption` (13), not `small` (12). The terms gate made the same move
          // for the same reason: `small` is the bottom of the ramp and belongs to
          // metadata and timestamps, not to the one line that tells a user what
          // they are agreeing to by tapping the button above it.
          Text('By continuing you agree to our', style: context.text.caption),
          _LegalLink(label: 'Terms', route: '/legal/terms'),
          Text('&', style: context.text.caption),
          _LegalLink(label: 'Privacy Policy', route: '/legal/privacy'),
        ],
      ),
    );
  }
}

class _LegalLink extends StatelessWidget {
  const _LegalLink({required this.label, required this.route});

  final String label;
  final String route;

  @override
  Widget build(BuildContext context) {
    return TextButton(
      onPressed: () => context.push(route),
      style: TextButton.styleFrom(
        // 48dp of height whatever the label does, per Material's touch-target
        // floor. The horizontal padding is also what spaces the run.
        minimumSize: const Size(0, 48),
        padding: const EdgeInsets.symmetric(horizontal: SomaSpacing.xs),
        foregroundColor: context.soma.primary,
      ),
      child: Text(
        label,
        style: context.text.caption.copyWith(
          color: context.soma.primary,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}

OutlineInputBorder _border(Color color) => OutlineInputBorder(
  borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
  borderSide: BorderSide(color: color, width: 1.5),
);
