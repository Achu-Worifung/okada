/// The Mobile Money networks a saved payment method can belong to.
///
/// `wire` values match the backend's `MomoProvider` enum.
enum MomoProvider {
  mtn('MTN Mobile Money'),
  vodafone('Telecel Cash'),
  airteltigo('AirtelTigo Money');

  const MomoProvider(this.label);

  final String label;

  String get wire => name;

  static MomoProvider fromWire(String value) => MomoProvider.values.firstWhere(
        (p) => p.name == value,
        orElse: () => MomoProvider.mtn,
      );
}

/// A user's saved Mobile Money account — pays for deliveries as a sender,
/// receives withdrawals as a rider.
class SavedPaymentMethod {
  const SavedPaymentMethod({
    required this.id,
    required this.provider,
    required this.phone,
    required this.accountName,
    required this.isDefault,
  });

  final String id;
  final MomoProvider provider;
  final String phone;
  final String accountName;
  final bool isDefault;

  factory SavedPaymentMethod.fromJson(Map<String, dynamic> json) =>
      SavedPaymentMethod(
        id: json['id'] as String,
        provider: MomoProvider.fromWire(json['provider'] as String),
        phone: json['phone'] as String,
        accountName: json['account_name'] as String,
        isDefault: json['is_default'] as bool? ?? false,
      );

  /// "MTN MoMo · 024…678" — compact identity for pickers and tiles.
  String get shortLabel {
    final digits = phone.replaceAll(RegExp(r'\D'), '');
    final tail = digits.length >= 3 ? digits.substring(digits.length - 3) : digits;
    return '${provider.label.split(' ').first} MoMo · …$tail';
  }
}
