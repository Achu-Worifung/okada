import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../core/theme/palette.dart';

/// One person the current user can reach on this trip (rider ↔ sender,
/// rider ↔ recipient), used to build the contact sheet.
class ContactTarget {
  const ContactTarget({
    required this.label,
    required this.target,
    this.subtitle,
    this.stopId,
  });

  /// Display name shown in the sheet (e.g. the recipient's name).
  final String label;

  /// Backend target key: 'sender' | 'rider' | 'recipient'.
  final String target;

  /// Optional role hint under the name (e.g. "Recipient").
  final String? subtitle;

  /// For a multi-drop recipient, which drop to reach.
  final String? stopId;
}

/// Places an in-trip call to [target] ('sender' | 'rider' | 'recipient')
/// through a masked number.
///
/// The backend brokers the bridge and returns a temporary proxy number; we hand
/// that to the dialer, so the two parties reach each other without either seeing
/// the other's real number. If the setup fails, the user is offered an SMS nudge
/// on the same masked pair as a fallback (the "call not answered" path).
Future<void> placeMaskedCall(
  BuildContext context,
  WidgetRef ref, {
  required String deliveryId,
  required String target,
  String? stopId,
}) async {
  final messenger = ScaffoldMessenger.of(context);
  try {
    final connection = await ref
        .read(callsApiProvider)
        .startCall(deliveryId, target, stopId: stopId);
    final launched = await launchUrl(
      Uri(scheme: 'tel', path: connection.dialNumber),
    );
    if (!launched) {
      _offerSmsFallback(messenger, ref, deliveryId, target, stopId);
    }
  } catch (error) {
    messenger.showSnackBar(
      SnackBar(
        content: Text(asApiException(error).message),
        action: SnackBarAction(
          label: 'Text instead',
          onPressed: () =>
              _sendSms(messenger, ref, deliveryId, target, stopId),
        ),
      ),
    );
  }
}

void _offerSmsFallback(
  ScaffoldMessengerState messenger,
  WidgetRef ref,
  String deliveryId,
  String target,
  String? stopId,
) {
  messenger.showSnackBar(
    SnackBar(
      content: const Text("Couldn't start the call."),
      action: SnackBarAction(
        label: 'Text instead',
        onPressed: () => _sendSms(messenger, ref, deliveryId, target, stopId),
      ),
    ),
  );
}

Future<void> _sendSms(
  ScaffoldMessengerState messenger,
  WidgetRef ref,
  String deliveryId,
  String target,
  String? stopId,
) async {
  try {
    await ref
        .read(callsApiProvider)
        .sendSmsFallback(deliveryId, target, stopId: stopId);
    messenger.showSnackBar(
      const SnackBar(content: Text('We let them know you tried to reach them.')),
    );
  } catch (error) {
    messenger.showSnackBar(
      SnackBar(content: Text(asApiException(error).message)),
    );
  }
}

/// Opens a persistent "who do you want to reach?" sheet for the trip.
///
/// With a single [targets] entry it dials straight away (no sheet); with more
/// than one it lists each party, so the same affordance works for the rider
/// (recipient + sender) and the sender (just the rider). Available for the whole
/// active trip, not only at pickup/drop-off.
Future<void> showContactSheet(
  BuildContext context,
  WidgetRef ref, {
  required String deliveryId,
  required List<ContactTarget> targets,
}) async {
  if (targets.isEmpty) return;
  if (targets.length == 1) {
    await placeMaskedCall(
      context,
      ref,
      deliveryId: deliveryId,
      target: targets.first.target,
      stopId: targets.first.stopId,
    );
    return;
  }
  await showModalBottomSheet<void>(
    context: context,
    backgroundColor: context.soma.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(26)),
    ),
    builder: (sheetContext) => SafeArea(
      top: false,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(22, 18, 22, 6),
            child: Text('Contact', style: context.text.h3),
          ),
          for (final t in targets)
            ListTile(
              leading: CircleAvatar(
                backgroundColor: context.soma.primaryTint,
                child: Icon(Icons.call, color: context.soma.primary, size: 20),
              ),
              title: Text(t.label, style: context.text.label),
              subtitle: t.subtitle != null
                  ? Text(t.subtitle!, style: context.text.caption)
                  : null,
              onTap: () {
                Navigator.of(sheetContext).pop();
                placeMaskedCall(
                  context,
                  ref,
                  deliveryId: deliveryId,
                  target: t.target,
                  stopId: t.stopId,
                );
              },
            ),
          const SizedBox(height: SomaSpacing.md),
        ],
      ),
    ),
  );
}

/// A round call button that reaches trip participants through masked numbers.
/// Tapping opens the contact sheet (or dials directly for a single target) — a
/// drop-in replacement for a raw `tel:` dial that never exposes a real number.
class ContactButton extends ConsumerWidget {
  const ContactButton({
    super.key,
    required this.deliveryId,
    required this.targets,
    this.semanticLabel = 'Contact',
    this.size = 38,
  });

  final String deliveryId;
  final List<ContactTarget> targets;
  final String semanticLabel;
  final double size;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Semantics(
      button: true,
      label: semanticLabel,
      child: InkWell(
        customBorder: const CircleBorder(),
        onTap: () =>
            showContactSheet(context, ref, deliveryId: deliveryId, targets: targets),
        child: Container(
          width: size,
          height: size,
          decoration: BoxDecoration(
            color: context.soma.primaryTint,
            shape: BoxShape.circle,
          ),
          child: Icon(Icons.call, size: size * 0.47, color: context.soma.primary),
        ),
      ),
    );
  }
}
