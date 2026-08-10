import 'package:dio/dio.dart';

import '../../booking/domain/entities.dart';
import '../domain/rider_offer.dart';

/// HTTP data source for the rider side: presence, heartbeat, offers and jobs.
class RiderApi {
  RiderApi(this._dio);

  final Dio _dio;

  /// Toggle availability. When going online, seed the current position.
  Future<void> setOnline(bool online, {double? lat, double? lng}) async {
    await _dio.post<Map<String, dynamic>>(
      '/riders/online',
      data: {'is_online': online, 'current_lat': lat, 'current_lng': lng},
    );
  }

  /// Periodic position ping while online (also feeds the sender's live map).
  Future<void> heartbeat(double lat, double lng) async {
    await _dio.post<void>('/riders/location', data: {'lat': lat, 'lng': lng});
  }

  /// Whether the backend currently considers this rider online. Used to re-sync
  /// availability after a cold start: a force-killed app loses the in-memory
  /// toggle, but the rider may still be online server-side (their `is_online`
  /// flag outlives the app until the offer grace window lapses), so the app can
  /// restore "online" instead of stranding them until a manual off/on.
  Future<bool> isOnline() async {
    final response = await _dio.get<Map<String, dynamic>>('/riders/me');
    return response.data?['is_online'] as bool? ?? false;
  }

  /// Accept an offer — atomically wins the job and returns the assigned delivery.
  Future<Delivery> acceptOffer(String deliveryId) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/offers/$deliveryId/accept',
    );
    return Delivery.fromJson(response.data!);
  }

  Future<void> declineOffer(String deliveryId) async {
    await _dio.post<void>('/riders/offers/$deliveryId/decline');
  }

  /// The offer currently outstanding for this rider, if any — lets the rider
  /// screen present the accept sheet on its own when it's opened from a
  /// notification tap, instead of waiting for a live `/ws/rider` frame that may
  /// have already been published (or that never arrives on a cold start).
  /// Null when nothing is outstanding.
  Future<RiderOffer?> currentOffer() async {
    try {
      final response =
          await _dio.get<Map<String, dynamic>>('/riders/offers/current');
      return RiderOffer.fromJson(response.data!);
    } on DioException catch (e) {
      if (e.response?.statusCode == 404) return null;
      rethrow;
    }
  }

  /// Advance the assigned job (picked_up → in_transit → delivered). [code] is
  /// the recipient's handover code, required to complete an OTP delivery.
  Future<Delivery> advance(
    String deliveryId,
    DeliveryStatus next, {
    String? code,
  }) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/deliveries/$deliveryId/status',
      data: {'status': next.wire, if (code != null) 'code': code},
    );
    return Delivery.fromJson(response.data!);
  }

  /// Upload the proof-of-delivery photo for a PHOTO-verified delivery.
  Future<Delivery> uploadProof(
    String deliveryId, {
    required List<int> bytes,
    required String filename,
  }) async {
    final form = FormData.fromMap({
      'file': MultipartFile.fromBytes(bytes, filename: filename),
    });
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/deliveries/$deliveryId/proof',
      data: form,
    );
    return Delivery.fromJson(response.data!);
  }

  /// Mark one waypoint delivered (multi-drop). [code] is the recipient's
  /// handover code, required when the delivery uses OTP verification.
  Future<Delivery> completeStop(
    String deliveryId,
    String stopId, {
    String? code,
  }) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/deliveries/$deliveryId/stops/$stopId/delivered',
      data: {if (code != null) 'code': code},
    );
    return Delivery.fromJson(response.data!);
  }

  /// Upload a waypoint's proof-of-delivery photo (photo-verified multi-drop).
  Future<Delivery> uploadStopProof(
    String deliveryId,
    String stopId, {
    required List<int> bytes,
    required String filename,
  }) async {
    final form = FormData.fromMap({
      'file': MultipartFile.fromBytes(bytes, filename: filename),
    });
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/deliveries/$deliveryId/stops/$stopId/proof',
      data: form,
    );
    return Delivery.fromJson(response.data!);
  }

  /// The rider's current in-progress job, if any — lets the active-job screen
  /// re-hydrate after a cold restart instead of relying solely on the router
  /// `extra` handed off at accept time. Null when there's nothing in progress.
  Future<Delivery?> getActiveJob() async {
    try {
      final response =
          await _dio.get<Map<String, dynamic>>('/riders/deliveries/active');
      return Delivery.fromJson(response.data!);
    } on DioException catch (e) {
      if (e.response?.statusCode == 404) return null;
      rethrow;
    }
  }

  /// The rider's completed job history (earnings screen).
  Future<List<Delivery>> deliveryHistory() async {
    final response = await _dio.get<List<dynamic>>('/riders/deliveries');
    return (response.data ?? [])
        .map((e) => Delivery.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Lifetime completed-delivery count, fare earned, and withdrawable balance.
  Future<RiderEarnings> earnings() async {
    final response = await _dio.get<Map<String, dynamic>>('/riders/earnings');
    return RiderEarnings.fromJson(response.data!);
  }

  /// Withdraw earnings to a saved Mobile Money account.
  Future<Payout> requestPayout(double amount, String paymentMethodId) async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/riders/payouts',
      data: {'amount': amount, 'payment_method_id': paymentMethodId},
    );
    return Payout.fromJson(response.data!);
  }

  /// Past withdrawals, newest first.
  Future<List<Payout>> payouts() async {
    final response = await _dio.get<List<dynamic>>('/riders/payouts');
    return (response.data ?? [])
        .map((e) => Payout.fromJson(e as Map<String, dynamic>))
        .toList();
  }
}

class RiderEarnings {
  const RiderEarnings({
    required this.completedDeliveries,
    required this.totalEarned,
    required this.totalWithdrawn,
    required this.availableBalance,
    this.held = 0,
    this.pendingClearance = 0,
  });

  final int completedDeliveries;
  final double totalEarned;
  final double totalWithdrawn;
  final double availableBalance;

  /// Fare frozen while a delivery is under review, and fare that has been
  /// earned but hasn't finished clearing yet. Both are already excluded from
  /// [availableBalance] — they exist so the screen can account for the gap
  /// between what a rider earned and what they can take out today, rather than
  /// leaving them to notice the shortfall at the withdraw sheet.
  final double held;
  final double pendingClearance;

  factory RiderEarnings.fromJson(Map<String, dynamic> json) => RiderEarnings(
        completedDeliveries: (json['completed_deliveries'] as num).toInt(),
        totalEarned: (json['total_earned'] as num).toDouble(),
        totalWithdrawn: (json['total_withdrawn'] as num?)?.toDouble() ?? 0,
        availableBalance: (json['available_balance'] as num?)?.toDouble() ?? 0,
        held: (json['held'] as num?)?.toDouble() ?? 0,
        pendingClearance: (json['pending_clearance'] as num?)?.toDouble() ?? 0,
      );
}

/// One withdrawal: pending while the transfer is in flight, then settled.
class Payout {
  const Payout({
    required this.id,
    required this.amount,
    required this.status,
    this.createdAt,
  });

  final String id;
  final double amount;
  final String status; // pending | success | failed
  final DateTime? createdAt;

  factory Payout.fromJson(Map<String, dynamic> json) => Payout(
        id: json['id'] as String,
        amount: (json['amount'] as num).toDouble(),
        status: json['status'] as String? ?? 'pending',
        createdAt: json['created_at'] != null
            ? DateTime.tryParse(json['created_at'] as String)
            : null,
      );
}
