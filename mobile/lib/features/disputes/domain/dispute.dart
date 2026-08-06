/// A sender's complaint about the rider who handled one of their deliveries.
///
/// Mirrors the backend `DisputeRead` schema. Filed from the tracking / activity
/// screens once a delivery has a rider on it; an operator reviews it and can
/// resolve, dismiss, or ban the rider.
class Dispute {
  const Dispute({
    required this.id,
    required this.deliveryId,
    required this.reason,
    required this.description,
    required this.status,
    required this.createdAt,
    this.resolutionNote,
    this.resolvedAt,
  });

  final String id;
  final String deliveryId;
  final DisputeReason reason;
  final String description;
  final DisputeStatus status;
  final String? resolutionNote;
  final DateTime createdAt;
  final DateTime? resolvedAt;

  factory Dispute.fromJson(Map<String, dynamic> json) => Dispute(
        id: json['id'] as String,
        deliveryId: json['delivery_id'] as String,
        reason: DisputeReason.fromWire(json['reason'] as String),
        description: json['description'] as String,
        status: DisputeStatus.fromWire(json['status'] as String),
        resolutionNote: json['resolution_note'] as String?,
        createdAt: DateTime.parse(json['created_at'] as String),
        resolvedAt: json['resolved_at'] == null
            ? null
            : DateTime.parse(json['resolved_at'] as String),
      );
}

/// Why a sender is disputing a rider. Wire values match the backend enum.
enum DisputeReason {
  damaged('damaged', 'Package damaged', 'It arrived broken or crushed.'),
  lost('lost', 'Package lost', 'It went missing and never arrived.'),
  notDelivered(
    'not_delivered',
    'Not delivered',
    'Marked delivered, but nothing was received.',
  ),
  delayed('late', 'Unreasonably late', 'The delivery took far too long.'),
  rudeBehaviour(
    'rude_behaviour',
    'Rude behaviour',
    'The rider was unprofessional or abusive.',
  ),
  unsafeRiding('unsafe_riding', 'Unsafe riding', 'The rider rode dangerously.'),
  overcharged('overcharged', 'Overcharged', 'They asked for more than the fare.'),
  other('other', 'Something else', 'A problem not covered above.');

  const DisputeReason(this.wire, this.label, this.hint);

  final String wire;
  final String label;
  final String hint;

  static DisputeReason fromWire(String value) =>
      DisputeReason.values.firstWhere(
        (r) => r.wire == value,
        orElse: () => DisputeReason.other,
      );
}

/// Where a dispute sits in the operator's review pipeline.
enum DisputeStatus {
  open('open', 'Open'),
  underReview('under_review', 'Under review'),
  resolved('resolved', 'Resolved'),
  dismissed('dismissed', 'Dismissed');

  const DisputeStatus(this.wire, this.label);

  final String wire;
  final String label;

  bool get isClosed =>
      this == DisputeStatus.resolved || this == DisputeStatus.dismissed;

  static DisputeStatus fromWire(String value) =>
      DisputeStatus.values.firstWhere(
        (s) => s.wire == value,
        orElse: () => DisputeStatus.open,
      );
}
