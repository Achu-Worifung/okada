import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/network/dio_client.dart';
import '../../../../core/theme/palette.dart';
import '../../../../core/theme/spacing.dart';
import '../../../../core/theme/typography.dart';
import '../../../../shared/widgets/primary_button.dart';
import '../shop_controller.dart';

/// Opens the "rate this store" sheet. Returns true if a review was submitted,
/// so the caller can refresh the store's reviews/rating.
///
/// Callers gate this on [reviewEligibilityProvider] — a review needs a
/// delivered order behind it, and this sheet is never the place a customer
/// finds that out. The backend still enforces the rule, and the sheet still
/// surfaces its refusal inline, but that path is now a race (an order
/// reviewed in another session), not the everyday case.
Future<bool> writeReview(
  BuildContext context,
  WidgetRef ref,
  String storeId,
) async {
  final submitted = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    builder: (_) => _WriteReviewSheet(storeId: storeId),
  );
  if (submitted == true) {
    ref.invalidate(storeReviewsProvider(storeId));
    ref.invalidate(storeDetailProvider(storeId));
    // The right to review is spent — whoever offered the action needs to stop
    // offering it.
    ref.invalidate(reviewEligibilityProvider(storeId));
  }
  return submitted == true;
}

class _WriteReviewSheet extends ConsumerStatefulWidget {
  const _WriteReviewSheet({required this.storeId});

  final String storeId;

  @override
  ConsumerState<_WriteReviewSheet> createState() => _WriteReviewSheetState();
}

class _WriteReviewSheetState extends ConsumerState<_WriteReviewSheet> {
  int _rating = 5;
  final _comment = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _comment.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(shopApiProvider).createReview(
            widget.storeId,
            rating: _rating,
            comment: _comment.text.trim().isEmpty ? null : _comment.text.trim(),
          );
      if (mounted) Navigator.of(context).pop(true);
    } catch (error) {
      if (mounted) setState(() => _error = asApiException(error).message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(
          22, 20, 22, MediaQuery.of(context).viewInsets.bottom + 20),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Rate this store', style: context.text.titleM),
          const SizedBox(height: 12),
          Row(
            children: [
              for (var i = 1; i <= 5; i++)
                IconButton(
                  onPressed: () => setState(() => _rating = i),
                  icon: Icon(
                    i <= _rating
                        ? Icons.star_rounded
                        : Icons.star_outline_rounded,
                    color: context.soma.primary,
                    size: 32,
                  ),
                ),
            ],
          ),
          const SizedBox(height: 8),
          TextField(
            controller: _comment,
            maxLines: 3,
            decoration: InputDecoration(
              hintText: 'Share a few words (optional)',
              border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
              ),
            ),
          ),
          if (_error != null) ...[
            const SizedBox(height: 8),
            Text(_error!,
                style: context.text.caption
                    .copyWith(color: context.soma.danger)),
          ],
          const SizedBox(height: 16),
          PrimaryButton(
            label: 'Submit review',
            busy: _busy,
            onPressed: _busy ? null : _submit,
          ),
        ],
      ),
    );
  }
}
