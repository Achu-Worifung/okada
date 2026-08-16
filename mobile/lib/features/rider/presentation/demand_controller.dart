import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/providers/providers.dart';
import '../../../shared/widgets/soma_map.dart';
import '../data/demand_api.dart';
import '../domain/demand_cell.dart';

final _demandApiProvider = Provider<DemandApi>(
  (ref) => DemandApi(ref.read(dioProvider)),
);

/// How far ahead the rider is looking. Zero is "now"; the chips on the rider
/// home offer a couple of hours out.
final demandHorizonProvider = StateProvider.autoDispose<int>((ref) => 0);

/// Whether the busy-areas overlay is drawn. On by default — it is the reason
/// the layer exists — but a rider navigating an active job can clear it.
final demandOverlayEnabledProvider = StateProvider.autoDispose<bool>((ref) => true);

/// The busy-areas layer for the rider map, refetched for the chosen horizon.
///
/// Polls like [nearbyRidersProvider] does, and keeps the last good result
/// through a failed fetch for the same reason — but every five minutes rather
/// than every six seconds. These cells come from a nightly rebuild bucketed by
/// the hour; nothing about them changes between one minute and the next, and a
/// rider's data bundle is their own money.
final demandHeatmapProvider =
    StreamProvider.autoDispose<DemandHeatmap?>((ref) async* {
  final api = ref.read(_demandApiProvider);
  final horizonH = ref.watch(demandHorizonProvider);
  final here =
      await ref.read(locationServiceProvider).currentLocation() ?? SomaMap.accra;

  DemandHeatmap? last;
  while (true) {
    try {
      last = await api.heatmap(
        here.latitude,
        here.longitude,
        horizonH: horizonH,
      );
    } catch (_) {
      // Keep the previous picture on a transient failure — a rider mid-ride
      // shouldn't watch the map empty itself because one poll timed out.
    }
    yield last;
    await Future<void>.delayed(const Duration(minutes: 5));
  }
});

/// The heatmap as the map wants it: bounds plus an intensity, scaled against
/// the busiest cell actually on screen. Empty when the rider has switched the
/// overlay off, so the toggle needs no branch at the call site.
final demandHeatCellsProvider = Provider.autoDispose<List<MapHeatCell>>((ref) {
  if (!ref.watch(demandOverlayEnabledProvider)) return const [];
  final heatmap = ref.watch(demandHeatmapProvider).valueOrNull;
  if (heatmap == null || heatmap.isEmpty) return const [];

  final peak = heatmap.peakScore;
  return [
    for (final cell in heatmap.cells)
      MapHeatCell(
        bounds: cell.bounds,
        intensity: peak > 0 ? cell.score / peak : 0,
      ),
  ];
});
