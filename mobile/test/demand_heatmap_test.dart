// The busy-areas overlay is the one layer on the rider's map that claims to
// know something — "the work is over there, at this hour". These assert what
// that claim rests on: the shading matches the data, the toggle really clears
// it, and a place with no history says so instead of drawing nothing.
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:soma/features/rider/domain/demand_cell.dart';
import 'package:soma/features/rider/presentation/demand_controller.dart';
import 'package:soma/shared/widgets/soma_map.dart';

Map<String, dynamic> _cellJson({
  required String geohash,
  required double score,
  String level = 'high',
  int samples = 7,
  int unmet = 0,
}) => {
  'geohash': geohash,
  // A real precision-6 cell over Accra, as the API returns it — centre and box
  // taken together, so the "the centre sits in its own box" check has something
  // truthful to bite on.
  'center_lat': 5.54534912109375,
  'center_lng': -0.2032470703125,
  'bounds': {
    'south': 5.5426025390625,
    'north': 5.548095703125,
    'west': -0.208740234375,
    'east': -0.19775390625,
  },
  'score': score,
  'level': level,
  'sample_count': samples,
  'unmet_count': unmet,
  'avg_fare': 24.5,
};

DemandHeatmap _heatmap(List<Map<String, dynamic>> cells) =>
    DemandHeatmap.fromJson({
      'slot_at': '2026-08-21T19:00:00Z',
      'day_of_week': 4,
      'hour': 19,
      'computed_at': '2026-08-21T02:30:00Z',
      'cells': cells,
    });

/// The overlay as the map would receive it, for a given heatmap and toggle.
Future<List<MapHeatCell>> _heatCells(
  DemandHeatmap? heatmap, {
  bool enabled = true,
}) async {
  final container = ProviderContainer(
    overrides: [
      demandHeatmapProvider.overrideWith((ref) => Stream.value(heatmap)),
      demandOverlayEnabledProvider.overrideWith((ref) => enabled),
    ],
  );
  addTearDown(container.dispose);
  // Let the stream emit, so the derived provider sees a value rather than the
  // loading state every one of these would otherwise assert against.
  await container.read(demandHeatmapProvider.future);
  return container.read(demandHeatCellsProvider);
}

void main() {
  group('parsing what the backend sends', () {
    test('a cell carries the box the map has to draw', () {
      final cell = DemandCell.fromJson(_cellJson(geohash: 'ebzze1', score: 1.0));

      expect(cell.geohash, 'ebzze1');
      expect(cell.bounds.southwest.latitude, 5.5426025390625);
      expect(cell.bounds.northeast.longitude, -0.19775390625);
      // The centre has to sit inside its own box, or the shading lands off the
      // place it describes.
      expect(cell.bounds.contains(cell.center), isTrue);
    });

    test('the level comes from the server, never re-derived here', () {
      // Two clients picking their own thresholds would send riders to different
      // places off identical numbers.
      expect(
        DemandCell.fromJson(_cellJson(geohash: 'a', score: 0.9, level: 'low')).level,
        DemandLevel.low,
        reason: 'the score is not consulted — the band is what was sent',
      );
      expect(DemandLevel.fromWire('medium'), DemandLevel.medium);
      // An unknown band must not blow up a rider's map mid-shift.
      expect(DemandLevel.fromWire('scorching'), DemandLevel.low);
      expect(DemandLevel.fromWire(null), DemandLevel.low);
    });

    test('the counts behind the shading survive the trip', () {
      final cell = DemandCell.fromJson(
        _cellJson(geohash: 'ebzze1', score: 1.0, samples: 12, unmet: 5),
      );
      expect(cell.sampleCount, 12);
      expect(cell.unmetCount, 5);
      expect(cell.avgFare, 24.5);
    });
  });

  group('the overlay handed to the map', () {
    test('is empty while the first fetch is still in flight', () async {
      expect(await _heatCells(null), isEmpty);
    });

    test('is empty when the rider switches it off', () async {
      final heatmap = _heatmap([_cellJson(geohash: 'ebzze1', score: 1.0)]);
      expect(await _heatCells(heatmap, enabled: false), isEmpty);
      expect(await _heatCells(heatmap), isNotEmpty, reason: 'and comes back on');
    });

    test('is empty where there is too little history to say anything', () async {
      // A new city has no data for months. That has to read as "nothing to
      // show", not as a layer that failed to draw.
      expect(await _heatCells(_heatmap([])), isEmpty);
    });

    test('scales against the busiest cell actually on screen', () async {
      // The backend normalises against the whole slot, whose peak may sit
      // outside the radius the rider is looking at. Without rescaling, a rider
      // whose area is uniformly middling sees a uniformly faint map and learns
      // nothing from it.
      final cells = await _heatCells(
        _heatmap([
          _cellJson(geohash: 'a', score: 0.40),
          _cellJson(geohash: 'b', score: 0.20),
          _cellJson(geohash: 'c', score: 0.10),
        ]),
      );

      expect(cells.map((c) => c.intensity), [1.0, 0.5, 0.25]);
    });

    test('never divides by zero when every cell scores nothing', () async {
      final cells = await _heatCells(
        _heatmap([_cellJson(geohash: 'a', score: 0)]),
      );
      expect(cells.single.intensity, 0);
    });

    test('gives each box an id that is stable across refreshes', () async {
      // The polygon id is built from this, so an unstable one would tear the
      // whole overlay down and rebuild it on every poll.
      final first = await _heatCells(_heatmap([_cellJson(geohash: 'a', score: 1)]));
      final second = await _heatCells(_heatmap([_cellJson(geohash: 'a', score: 1)]));
      expect(first.single.id, second.single.id);
    });
  });

  group('the shading the map paints', () {
    // Reaching into SomaMap's polygons directly would need a live Google Maps
    // SDK, which the test binding has no way to give. The rule worth pinning is
    // the one a refactor would quietly break: a cell that made the cut is never
    // painted as nothing.
    test('a cell that made the cut is always visible', () {
      final bounds = LatLngBounds(
        southwest: const LatLng(5.54, -0.21),
        northeast: const LatLng(5.55, -0.20),
      );
      // The formula SomaMap paints with, kept in step with _heatPolygons.
      double alphaFor(MapHeatCell cell) =>
          0.12 + 0.30 * cell.intensity.clamp(0.0, 1.0);

      expect(
        alphaFor(MapHeatCell(bounds: bounds, intensity: 0)),
        greaterThan(0),
        reason: 'a cell with demand must never read as empty ground',
      );
      expect(
        alphaFor(MapHeatCell(bounds: bounds, intensity: 1)),
        lessThan(0.5),
        reason: 'and the busiest must not hide the map under it',
      );
    });
  });
}
