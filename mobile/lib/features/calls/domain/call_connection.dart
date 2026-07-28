/// What the client needs to place an in-trip masked call: the temporary number
/// to dial. The counterpart's real number is never sent — only this masked
/// [dialNumber], which routes through the telephony provider for the trip.
class CallConnection {
  const CallConnection({
    required this.sessionId,
    required this.target,
    required this.targetLabel,
    required this.dialNumber,
  });

  final String sessionId;

  /// Who this call reaches: 'sender' | 'rider' | 'recipient'.
  final String target;

  /// A display name the caller already knows (e.g. the recipient's name).
  final String targetLabel;

  /// The masked number to hand to the dialer.
  final String dialNumber;

  factory CallConnection.fromJson(Map<String, dynamic> json) => CallConnection(
        sessionId: json['session_id'] as String,
        target: json['target'] as String,
        targetLabel: json['target_label'] as String? ?? '',
        dialNumber: json['dial_number'] as String,
      );
}
