// The dark scheme is only real if widgets actually repaint into it. These
// assert the plumbing (theme carries the palette, screens read it, contrast
// holds) rather than eyeballing a screenshot.
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:soma/core/storage/theme_storage.dart';
import 'package:soma/core/theme/app_theme.dart';
import 'package:soma/core/theme/colors.dart';
import 'package:soma/core/theme/map_style.dart';
import 'package:soma/core/theme/palette.dart';
import 'package:soma/core/theme/theme_controller.dart';
import 'package:soma/core/theme/typography.dart';
import 'package:soma/features/account/presentation/widgets/appearance_selector.dart';
import 'package:soma/shared/widgets/primary_button.dart';

double _channel(double c) =>
    c <= 0.03928 ? c / 12.92 : math.pow((c + 0.055) / 1.055, 2.4).toDouble();

double _luminance(Color c) =>
    0.2126 * _channel(c.r) + 0.7152 * _channel(c.g) + 0.0722 * _channel(c.b);

/// WCAG contrast ratio between two opaque colours.
double _contrast(Color a, Color b) {
  final la = _luminance(a);
  final lb = _luminance(b);
  final hi = math.max(la, lb);
  final lo = math.min(la, lb);
  return (hi + 0.05) / (lo + 0.05);
}

Widget _app({required Brightness platform, required Widget child}) => MaterialApp(
      theme: SomaTheme.light(),
      darkTheme: SomaTheme.dark(),
      themeMode:
          platform == Brightness.dark ? ThemeMode.dark : ThemeMode.light,
      home: Scaffold(body: child),
    );

class _FakeThemeStorage implements ThemeStorage {
  ThemeMode? saved;

  @override
  Future<ThemeMode> read() async => saved ?? ThemeMode.system;

  @override
  Future<void> write(ThemeMode mode) async => saved = mode;
}

void main() {
  Future<SomaPalette> paletteUnder(WidgetTester tester, Brightness b) async {
    late SomaPalette seen;
    await tester.pumpWidget(
      _app(
        platform: b,
        child: Builder(builder: (context) {
          seen = context.soma;
          return const SizedBox();
        }),
      ),
    );
    return seen;
  }

  testWidgets('the dark theme hands screens the dark palette', (tester) async {
    final seen = await paletteUnder(tester, Brightness.dark);
    expect(seen.surface, SomaPalette.dark.surface);
    expect(seen.primary, SomaPalette.dark.primary);
  });

  testWidgets('the light theme hands screens the light palette',
      (tester) async {
    final seen = await paletteUnder(tester, Brightness.light);
    expect(seen.surface, SomaPalette.light.surface);
    expect(seen.primary, SomaPalette.light.primary);
  });

  testWidgets('a real widget repaints into the dark scheme', (tester) async {
    await tester.pumpWidget(
      _app(
        platform: Brightness.dark,
        child: PrimaryButton(label: 'Book', onPressed: () {}),
      ),
    );
    // Reading colour through the theme is what makes this true; a const token
    // would have stayed the light green on a near-black surface.
    final material = tester.widget<Material>(
      find.descendant(
        of: find.byType(PrimaryButton),
        matching: find.byType(Material),
      ),
    );
    expect(material.color, SomaPalette.dark.primary);
  });

  test('dark text clears AA against its own surfaces', () {
    const p = SomaPalette.dark;
    // The light primary (#00A35C) sits near 3:1 on near-black, which is why the
    // dark scheme lifts it rather than reusing the token.
    expect(_contrast(p.ink, p.bgSoft), greaterThan(4.5));
    expect(_contrast(p.textSecondary, p.bgSoft), greaterThan(4.5));
    expect(_contrast(p.textMuted, p.bgSoft), greaterThan(4.5));
    expect(_contrast(p.primary, p.bgSoft), greaterThan(4.5));
    expect(_contrast(p.primaryTextOnTint, p.primaryTint), greaterThan(4.5));
  });

  test('light text still clears AA', () {
    const p = SomaPalette.light;
    expect(_contrast(p.ink, p.surface), greaterThan(4.5));
    expect(_contrast(p.textSecondary, p.surface), greaterThan(4.5));
    expect(_contrast(p.textMuted, p.surface), greaterThan(4.5));
    expect(_contrast(p.primaryTextOnTint, p.primaryTint), greaterThan(4.5));
  });

  test('the chip fill is a step off the canvas, not the canvas', () {
    // The icon chips, empty-state circles, unselected chips, the reconnecting
    // pill and the skeleton base all draw a fill that has to read as sitting
    // *on* the background. They used to take `bgSoft`, which is the scheme's
    // own backdrop — the same colour as the scaffold in dark — so in dark they
    // rendered as nothing and left their glyphs floating. `surfaceRaised` is
    // the token that means one tonal step up, and it has to actually be one.
    for (final (name, p, canvas) in [
      ('light', SomaPalette.light, SomaColors.surface),
      ('dark', SomaPalette.dark, SomaDarkColors.bg),
    ]) {
      expect(
        p.surfaceRaised,
        isNot(canvas),
        reason: 'the $name chip fill collapses onto its own background',
      );
      // Text still has to survive the fill it landed on. The greys were tuned
      // against the soft fills, and this is now one of them.
      expect(_contrast(p.ink, p.surfaceRaised), greaterThan(4.5),
          reason: '$name ink on the chip fill');
      expect(_contrast(p.textSecondary, p.surfaceRaised), greaterThan(4.5),
          reason: '$name secondary on the chip fill');
      expect(_contrast(p.textMuted, p.surfaceRaised), greaterThan(4.5),
          reason: '$name muted on the chip fill');
      expect(_contrast(p.textSlate, p.surfaceRaised), greaterThan(4.5),
          reason: '$name slate glyph on the chip fill');
    }

    // The map's rider collar is the one caller that genuinely wants the
    // backdrop, and it keeps `bgSoft`. Pinned so a future tidy-up doesn't
    // "consistently" sweep it into the chip token and turn the collar into a
    // headlight on the dark map.
    expect(SomaPalette.dark.bgSoft, SomaDarkColors.bg);
  });

  test('the bundled type ramp is what renders', () {
    // The ramp used to be built through google_fonts, which fetched five files
    // from fonts.gstatic.com on first launch and fell back to Roboto when that
    // failed — on the data this app targets, a coin flip on the whole type
    // system. The family is now bundled; this pins the name that pubspec
    // declares, since a typo fails silently as a fallback face.
    expect(SomaTextTheme(SomaPalette.light).h1.fontFamily, somaFontFamily);
    expect(SomaTheme.light().textTheme.bodyMedium?.fontFamily, somaFontFamily);
    expect(SomaTheme.dark().textTheme.bodyMedium?.fontFamily, somaFontFamily);
  });

  // The bug these cover: the ramp used to bake the light scheme's near-black
  // ink into every style, so a dark background arrived with dark text on it.
  // Colour is part of hierarchy here, so the ramp carries it — which means the
  // ramp has to be checked per scheme, not just the palette.
  group('the type ramp follows the scheme', () {
    for (final (name, palette) in [
      ('light', SomaPalette.light),
      ('dark', SomaPalette.dark),
    ]) {
      test('$name: every style takes its colour from the palette', () {
        final t = SomaTextTheme(palette);
        for (final (style, label) in [
          (t.display, 'display'),
          (t.h1, 'h1'),
          (t.h2, 'h2'),
          (t.h3, 'h3'),
          (t.titleM, 'titleM'),
          (t.label, 'label'),
          (t.labelBold, 'labelBold'),
        ]) {
          expect(style.color, palette.ink, reason: '$label should be ink');
        }
        expect(t.body.color, palette.textSecondary);
        expect(t.caption.color, palette.textMuted);
        expect(t.small.color, palette.textMuted);
        expect(t.button.color, palette.onPrimary);
      });

      test('$name: every style clears AA on the surfaces it sits on', () {
        final t = SomaTextTheme(palette);
        final surfaces = {
          'surface': palette.surface,
          'bgSoft': palette.bgSoft,
          'bgSofter': palette.bgSofter,
          'surfaceRaised': palette.surfaceRaised,
        };
        final styles = {
          'display': t.display,
          'h1': t.h1,
          'h2': t.h2,
          'h3': t.h3,
          'titleM': t.titleM,
          'label': t.label,
          'labelBold': t.labelBold,
          'body': t.body,
          'caption': t.caption,
          'small': t.small,
        };
        for (final surface in surfaces.entries) {
          for (final style in styles.entries) {
            expect(
              _contrast(style.value.color!, surface.value),
              greaterThanOrEqualTo(4.5),
              reason: '${style.key} on ${surface.key} ($name)',
            );
          }
        }
      });
    }
  });

  // Both accents are load-bearing in two directions at once: they fill shapes
  // that carry a label, and they *are* small text on the page (the active nav
  // label at 12px, every error message, every destructive action). Those are
  // the same ratio, so each accent owes 4.5 both ways.
  group('the accents clear AA in both directions', () {
    for (final (name, p) in [
      ('light', SomaPalette.light),
      ('dark', SomaPalette.dark),
    ]) {
      test('$name: as a fill under its own label', () {
        expect(
          _contrast(p.onPrimary, p.primary),
          greaterThanOrEqualTo(4.5),
          reason: 'onPrimary on primary ($name)',
        );
        expect(
          _contrast(p.onDanger, p.danger),
          greaterThanOrEqualTo(4.5),
          reason: 'onDanger on danger ($name)',
        );
        expect(
          _contrast(p.onPrimaryDisabled, p.primaryDisabled),
          greaterThanOrEqualTo(4.5),
          reason: 'onPrimaryDisabled on primaryDisabled ($name)',
        );
      });

      test('$name: as small text on the surfaces it sits on', () {
        for (final surface in {
          'surface': p.surface,
          'bgSoft': p.bgSoft,
          'bgSofter': p.bgSofter,
        }.entries) {
          expect(
            _contrast(p.primary, surface.value),
            greaterThanOrEqualTo(4.5),
            reason: 'primary as text on ${surface.key} ($name)',
          );
          expect(
            _contrast(p.danger, surface.value),
            greaterThanOrEqualTo(4.5),
            reason: 'danger as text on ${surface.key} ($name)',
          );
        }
      });
    }

    test('the disabled fill still reads as a different button', () {
      // Deepening the primary once collapsed these to 1.02:1 — same-looking
      // button, enabled or not. Separation here is the affordance.
      for (final (name, p) in [
        ('light', SomaPalette.light),
        ('dark', SomaPalette.dark),
      ]) {
        expect(
          _contrast(p.primary, p.primaryDisabled),
          greaterThanOrEqualTo(3.0),
          reason: 'primary vs primaryDisabled ($name)',
        );
      }
    });
  });

  group('the appearance switcher', () {
    /// Stands in for secure storage, which has no platform channel under test.
    late _FakeThemeStorage storage;

    Widget harness({ThemeMode initial = ThemeMode.system}) => ProviderScope(
          overrides: [
            themeStorageProvider.overrideWithValue(storage),
            initialThemeModeProvider.overrideWithValue(initial),
          ],
          child: Consumer(
            builder: (context, ref, _) => MaterialApp(
              theme: SomaTheme.light(),
              darkTheme: SomaTheme.dark(),
              themeMode: ref.watch(themeModeProvider),
              home: const Scaffold(body: AppearanceSelector()),
            ),
          ),
        );

    setUp(() => storage = _FakeThemeStorage());

    testWidgets('starts on the persisted choice', (tester) async {
      await tester.pumpWidget(harness(initial: ThemeMode.dark));
      final selector = tester.widget<SegmentedButton<ThemeMode>>(
        find.byType(SegmentedButton<ThemeMode>),
      );
      expect(selector.selected, {ThemeMode.dark});
    });

    testWidgets('picking Dark repaints the app and saves the choice',
        (tester) async {
      await tester.pumpWidget(harness());

      // Sanity: the harness starts light, so this proves the repaint below.
      final before = tester.element(find.byType(AppearanceSelector));
      expect(before.soma.surface, SomaPalette.light.surface);

      await tester.tap(find.text('Dark'));
      await tester.pumpAndSettle();

      final after = tester.element(find.byType(AppearanceSelector));
      expect(after.soma.surface, SomaPalette.dark.surface);
      expect(after.soma.ink, SomaPalette.dark.ink);
      expect(storage.saved, ThemeMode.dark);
    });

    testWidgets('survives a narrow phone at 200% font size', (tester) async {
      // Android font size goes to 200%, and three labels plus the tick have to
      // fit a 360dp screen inside the Account screen's 26dp gutters.
      tester.view.physicalSize = const Size(360, 800);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            themeStorageProvider.overrideWithValue(storage),
            initialThemeModeProvider.overrideWithValue(ThemeMode.system),
          ],
          child: MaterialApp(
            theme: SomaTheme.light(),
            home: MediaQuery(
              data: const MediaQueryData(textScaler: TextScaler.linear(2.0)),
              child: const Scaffold(
                body: Padding(
                  padding: EdgeInsets.symmetric(horizontal: 26),
                  child: AppearanceSelector(),
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
    });

    testWidgets('offers a way back to light and to following the system',
        (tester) async {
      await tester.pumpWidget(harness(initial: ThemeMode.dark));

      await tester.tap(find.text('Light'));
      await tester.pumpAndSettle();
      expect(
        tester.element(find.byType(AppearanceSelector)).soma.surface,
        SomaPalette.light.surface,
      );
      expect(storage.saved, ThemeMode.light);

      await tester.tap(find.text('System'));
      await tester.pumpAndSettle();
      expect(storage.saved, ThemeMode.system);
    });
  });

  test('the dark scheme spends no shadow', () {
    // DESIGN.md's One-Shadow Rule buys exactly one glow, and it is a light
    // scheme device: on near-black it reads as smear.
    expect(SomaPalette.light.primaryGlow, isNotNull);
    expect(SomaPalette.dark.primaryGlow, isNull);
  });

  // The map is the one surface Flutter doesn't paint, so nothing above catches
  // it: the palette can be perfect while the SDK still serves daylight tiles.
  group('the map follows the scheme', () {
    test('dark is styled and light keeps the SDK tiles', () {
      expect(SomaMapStyle.forBrightness(Brightness.dark), isNotNull);
      expect(SomaMapStyle.forBrightness(Brightness.light), isNull);
    });

    test('the dark style is a shape the SDK will accept', () {
      // A malformed style isn't an error — the SDK drops it and the map comes
      // back light, which looks like the feature was never built.
      final rules = jsonDecode(SomaMapStyle.dark) as List<dynamic>;
      expect(rules, isNotEmpty);
      for (final rule in rules.cast<Map<String, dynamic>>()) {
        final stylers = rule['stylers'] as List<dynamic>;
        expect(stylers, hasLength(1), reason: 'one styler per rule: $rule');
        final styler = stylers.single as Map<String, dynamic>;
        final color = styler['color'] as String?;
        if (color != null) {
          expect(
            color,
            matches(RegExp(r'^#[0-9a-f]{6}$')),
            reason: 'opaque #rrggbb is the styler grammar: $rule',
          );
        } else {
          expect(styler['visibility'], 'off', reason: 'unknown styler: $rule');
        }
      }
    });

    test('map labels stay readable on the tones they land on', () {
      // Place names on a dark map are how someone confirms the rider is where
      // the sheet says they are; they're small text and owe the same 4.5.
      const cases = <String, (Color, Color)>{
        'locality on base': (SomaDarkColors.ink, SomaDarkColors.mapBase),
        'default on base': (SomaDarkColors.textSecondary, SomaDarkColors.mapBase),
        'road on road': (SomaDarkColors.textSecondary, SomaDarkColors.mapRoad),
        'road on highway': (
          SomaDarkColors.textSecondary,
          SomaDarkColors.mapRoadMajor,
        ),
        'poi on block': (SomaDarkColors.textMuted, SomaDarkColors.mapBlock),
        'poi on park': (SomaDarkColors.textMuted, SomaDarkColors.mapPark),
        'water on water': (SomaDarkColors.textMuted, SomaDarkColors.mapWater),
      };
      cases.forEach((name, pair) {
        expect(
          _contrast(pair.$1, pair.$2),
          greaterThanOrEqualTo(4.5),
          reason: name,
        );
      });
    });

    test('the tones climb in a ladder the eye can still read', () {
      // Depth on the dark map is tone, not borders. The ladder is narrow by
      // design, but each rung has to stay visible: roads that sit a hair above
      // the ground they cross are roads nobody can follow at arm's length in
      // the dark.
      const ladder = <String, Color>{
        'water': SomaDarkColors.mapWater,
        'base': SomaDarkColors.mapBase,
        'block': SomaDarkColors.mapBlock,
        'road': SomaDarkColors.mapRoad,
        'highway': SomaDarkColors.mapRoadMajor,
      };
      final rungs = ladder.entries.toList();
      for (var i = 1; i < rungs.length; i++) {
        expect(
          _luminance(rungs[i].value),
          greaterThan(_luminance(rungs[i - 1].value)),
          reason: '${rungs[i].key} sits above ${rungs[i - 1].key}',
        );
      }
      // Park is off the ladder on purpose: it lands level with block and is
      // told apart by hue, the one place on this map where a green tone is
      // identification rather than the Signal Green's "go".
      expect(
        _luminance(SomaDarkColors.mapPark),
        greaterThan(_luminance(SomaDarkColors.mapBase)),
        reason: 'park sits above the ground it interrupts',
      );
      // The two rungs a rider actually navigates by, against what they cross.
      expect(
        _contrast(SomaDarkColors.mapRoad, SomaDarkColors.mapBase),
        greaterThanOrEqualTo(1.25),
        reason: 'a road against the ground',
      );
      expect(
        _contrast(SomaDarkColors.mapRoadMajor, SomaDarkColors.mapRoad),
        greaterThanOrEqualTo(1.2),
        reason: 'a highway against an ordinary road',
      );
    });

    test('the route and the rider stay the brightest marks on the map', () {
      // Live status is the hero: the green line and the rider pip have to win
      // against every tone they cross, at the 3:1 a graphical object owes.
      for (final tone in {
        'base': SomaDarkColors.mapBase,
        'block': SomaDarkColors.mapBlock,
        'park': SomaDarkColors.mapPark,
        'road': SomaDarkColors.mapRoad,
        'highway': SomaDarkColors.mapRoadMajor,
        'water': SomaDarkColors.mapWater,
      }.entries) {
        expect(
          _contrast(SomaDarkColors.primary, tone.value),
          greaterThanOrEqualTo(3.0),
          reason: 'the route line over ${tone.key}',
        );
      }
      // The rider marker's collar is the scheme's own backdrop, so it has to
      // separate from the tiles it sits on rather than glare against them.
      expect(
        _contrast(SomaPalette.dark.bgSoft, SomaDarkColors.mapBase),
        lessThan(_contrast(SomaDarkColors.primary, SomaDarkColors.mapBase)),
        reason: 'the collar must not out-shout the pip it frames',
      );
    });
  });
}
