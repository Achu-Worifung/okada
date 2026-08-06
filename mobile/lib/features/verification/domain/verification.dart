import 'package:flutter/material.dart';

/// The documents a rider must submit. Wire values match the backend enum.
enum DocType {
  ghanaCard('ghana_card'),
  license('license'),
  insurance('insurance'),
  selfie('selfie');

  const DocType(this.wire);
  final String wire;

  static DocType fromWire(String value) =>
      DocType.values.firstWhere((d) => d.wire == value);

  String get label => switch (this) {
        DocType.ghanaCard => 'Ghana Card',
        DocType.license => "Rider's licence",
        DocType.insurance => 'Motorbike insurance',
        DocType.selfie => 'Selfie',
      };

  String get hint => switch (this) {
        DocType.ghanaCard => 'Front of your national ID card',
        DocType.license => 'Your valid Class A licence',
        DocType.insurance => 'Current insurance certificate',
        DocType.selfie => 'A clear photo of your face',
      };

  IconData get icon => switch (this) {
        DocType.ghanaCard => Icons.badge_outlined,
        DocType.license => Icons.credit_card_outlined,
        DocType.insurance => Icons.shield_outlined,
        DocType.selfie => Icons.face_outlined,
      };
}

enum DocStatus {
  pending,
  approved,
  rejected;

  static DocStatus fromWire(String value) => switch (value) {
        'approved' => DocStatus.approved,
        'rejected' => DocStatus.rejected,
        _ => DocStatus.pending,
      };
}

enum VerificationStatus {
  incomplete,
  pending,
  actionNeeded,
  approved;

  static VerificationStatus fromWire(String value) => switch (value) {
        'pending' => VerificationStatus.pending,
        'action_needed' => VerificationStatus.actionNeeded,
        'approved' => VerificationStatus.approved,
        _ => VerificationStatus.incomplete,
      };

  bool get isApproved => this == VerificationStatus.approved;
}

/// One submitted document and its review state.
class RiderDocument {
  const RiderDocument({
    required this.id,
    required this.type,
    required this.status,
    this.note,
    this.expiresAt,
  });

  final String id;
  final DocType type;
  final DocStatus status;

  /// Reviewer feedback shown when a document is rejected.
  final String? note;

  /// When the document stops being valid (licence/insurance/ID), or null for
  /// documents that don't expire. The rider is reminded as this approaches.
  final DateTime? expiresAt;

  factory RiderDocument.fromJson(Map<String, dynamic> json) => RiderDocument(
        id: json['id'] as String,
        type: DocType.fromWire(json['type'] as String),
        status: DocStatus.fromWire(json['status'] as String),
        note: json['note'] as String?,
        expiresAt: json['expires_at'] != null
            ? DateTime.tryParse(json['expires_at'] as String)
            : null,
      );
}

/// The rider's verification dashboard.
class Verification {
  const Verification({
    required this.status,
    required this.required,
    required this.documents,
  });

  final VerificationStatus status;
  final List<DocType> required;
  final List<RiderDocument> documents;

  /// The submitted document for [type], if any.
  RiderDocument? docFor(DocType type) {
    for (final d in documents) {
      if (d.type == type) return d;
    }
    return null;
  }

  factory Verification.fromJson(Map<String, dynamic> json) => Verification(
        status: VerificationStatus.fromWire(json['status'] as String),
        required: (json['required'] as List)
            .map((e) => DocType.fromWire(e as String))
            .toList(),
        documents: (json['documents'] as List? ?? [])
            .map((e) => RiderDocument.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}
