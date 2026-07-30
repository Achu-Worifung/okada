import 'dart:convert';

import 'package:flutter/material.dart';

import 'colors.dart';

/// The Google Maps tile style, per scheme.
///
/// The map is the one surface in the app that isn't drawn by Flutter, so it
/// doesn't follow the palette on its own: in dark mode the SDK kept serving its
/// stock daylight tiles, which put a sheet of near-white under a near-black
/// status sheet — the brightest thing on the screen was the thing the user
/// wasn't reading.
///
/// Light returns null (the SDK's own tiles), and that's deliberate rather than
/// unfinished work: stock light already sits where the light app sits, and
/// Google's cartography is better than a re-tint of it. Dark has no such
/// default, so it's drawn here from the same `map*` tokens the illustrated map
/// on the welcome screen uses — the two maps in the app are finally the same
/// drawing.
///
/// Rules are applied in order; a later rule wins for the same selector.
abstract final class SomaMapStyle {
  /// The style for [brightness], or null to leave the SDK's own tiles alone.
  static String? forBrightness(Brightness brightness) =>
      brightness == Brightness.dark ? dark : null;

  /// Built once, at first use, and handed to `GoogleMap.style`.
  static final String dark = jsonEncode(_darkRules);

  static List<Map<String, Object?>> get _darkRules => [
        // The canvas, and the label ramp over it. Text is never a const here
        // either: locality names are the brightest ink on the map, roads step
        // down to secondary, everything else sits at muted, so the map carries
        // the same weight-and-tone hierarchy the rest of the app does.
        _paint(element: 'geometry', color: SomaDarkColors.mapBase),
        _paint(
          element: 'labels.text.fill',
          color: SomaDarkColors.textSecondary,
        ),
        _paint(element: 'labels.text.stroke', color: SomaDarkColors.bg),
        // Google's own POI glyphs are a field of saturated pictograms. On a
        // scheme whose whole argument is that green means *go*, they'd be the
        // loudest colour on screen and none of it would mean anything — and
        // they compete with the pickup / drop-off / rider pins, which are the
        // only marks on this map the user needs to find.
        _hide(element: 'labels.icon'),

        _hide(feature: 'administrative.land_parcel'),
        _paint(
          feature: 'administrative',
          element: 'geometry.stroke',
          color: SomaDarkColors.border,
        ),
        _paint(
          feature: 'administrative.locality',
          element: 'labels.text.fill',
          color: SomaDarkColors.ink,
        ),

        // Built-up land stays the canvas rather than taking [mapBlock]. Accra is
        // dense enough that man_made covers nearly the whole viewport, so
        // tinting it floods the map with the block tone and leaves the roads
        // drawn a hair above their own background. Blocks are reserved for the
        // discrete polygons that should read as *objects* on the ground.
        _paint(
          feature: 'landscape',
          element: 'geometry',
          color: SomaDarkColors.mapBase,
        ),

        _paint(
          feature: 'poi',
          element: 'geometry',
          color: SomaDarkColors.mapBlock,
        ),
        _paint(
          feature: 'poi',
          element: 'labels.text.fill',
          color: SomaDarkColors.textMuted,
        ),
        // Parks keep their own tone, not the Signal Green: green on this map
        // means the route, and one green has to mean one thing.
        _paint(
          feature: 'poi.park',
          element: 'geometry',
          color: SomaDarkColors.mapPark,
        ),

        // Roads are the map's structure, so they're the one place the tonal
        // steps are allowed to widen. Local and arterial share a tone; highways
        // take the top step. Every road is cased in [mapBase] so a junction
        // reads as separate ribbons rather than a single blob.
        _paint(
          feature: 'road',
          element: 'geometry',
          color: SomaDarkColors.mapRoad,
        ),
        _paint(
          feature: 'road',
          element: 'geometry.stroke',
          color: SomaDarkColors.mapBase,
        ),
        _paint(
          feature: 'road',
          element: 'labels.text.fill',
          color: SomaDarkColors.textSecondary,
        ),
        _paint(
          feature: 'road.highway',
          element: 'geometry',
          color: SomaDarkColors.mapRoadMajor,
        ),
        _paint(
          feature: 'road.highway',
          element: 'geometry.stroke',
          color: SomaDarkColors.mapBase,
        ),

        _paint(
          feature: 'transit',
          element: 'geometry',
          color: SomaDarkColors.mapBlock,
        ),
        _paint(
          feature: 'transit',
          element: 'labels.text.fill',
          color: SomaDarkColors.textMuted,
        ),

        _paint(
          feature: 'water',
          element: 'geometry',
          color: SomaDarkColors.mapWater,
        ),
        _paint(
          feature: 'water',
          element: 'labels.text.fill',
          color: SomaDarkColors.textMuted,
        ),
      ];

  static Map<String, Object?> _paint({
    String? feature,
    required String element,
    required Color color,
  }) =>
      _rule(feature, element, {'color': _hex(color)});

  static Map<String, Object?> _hide({String? feature, String? element}) =>
      _rule(feature, element, const {'visibility': 'off'});

  static Map<String, Object?> _rule(
    String? feature,
    String? element,
    Map<String, Object?> styler,
  ) =>
      {
        if (feature != null) 'featureType': feature,
        if (element != null) 'elementType': element,
        'stylers': [styler],
      };

  /// Google's styler wants `#rrggbb`; alpha isn't part of the grammar, and the
  /// map tokens are all opaque.
  static String _hex(Color color) =>
      '#${(color.toARGB32() & 0xFFFFFF).toRadixString(16).padLeft(6, '0')}';
}
