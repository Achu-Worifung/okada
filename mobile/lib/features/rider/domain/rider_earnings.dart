import '../../booking/domain/entities.dart';

/// A rider's completed-work summary plus the delivered jobs behind it.
class RiderEarnings {
  const RiderEarnings({
    required this.totalEarned,
    required this.deliveriesCompleted,
    required this.ratingCount,
    required this.deliveries,
    this.averageRating,
  });

  final double totalEarned;
  final int deliveriesCompleted;
  final double? averageRating;
  final int ratingCount;
  final List<Delivery> deliveries;

  factory RiderEarnings.fromJson(Map<String, dynamic> json) => RiderEarnings(
        totalEarned: (json['total_earned'] as num).toDouble(),
        deliveriesCompleted: json['deliveries_completed'] as int,
        averageRating: (json['average_rating'] as num?)?.toDouble(),
        ratingCount: json['rating_count'] as int,
        deliveries: (json['deliveries'] as List? ?? [])
            .map((e) => Delivery.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}
