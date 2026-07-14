import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/colors.dart';
import '../../../core/theme/typography.dart';
import 'rider_controller.dart';
import 'rider_job_screen.dart';

/// Re-hydrates the rider's active job when `/rider/job/:id` is opened without
/// the in-memory `extra` handoff from accept (a cold restart, or a deep link).
/// Falls back to rider home if there's no active job to load.
class RiderJobLoader extends ConsumerWidget {
  const RiderJobLoader({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final active = ref.watch(riderActiveDeliveryProvider);
    return active.when(
      loading: () => const _Spinner(),
      error: (e, _) => _ErrorScaffold(message: asApiException(e).message),
      data: (delivery) {
        if (delivery == null) {
          WidgetsBinding.instance.addPostFrameCallback((_) {
            if (context.mounted) context.go('/rider');
          });
          return const _Spinner();
        }
        return RiderJobScreen(delivery: delivery);
      },
    );
  }
}

class _Spinner extends StatelessWidget {
  const _Spinner();

  @override
  Widget build(BuildContext context) => const Scaffold(
        body: Center(child: CircularProgressIndicator(color: SomaColors.primary)),
      );
}

class _ErrorScaffold extends StatelessWidget {
  const _ErrorScaffold({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Scaffold(
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text("Couldn't load your job", style: SomaText.h3),
                const SizedBox(height: 8),
                Text(message, style: SomaText.body, textAlign: TextAlign.center),
              ],
            ),
          ),
        ),
      );
}
