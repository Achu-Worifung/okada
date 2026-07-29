// The dark scheme is only real if widgets actually repaint into it. These
// assert the plumbing (theme carries the palette, screens read it, contrast
// holds) rather than eyeballing a screenshot.
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:soma/core/theme/app_theme.dart';
import 'package:soma/core/theme/palette.dart';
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
    // The disabled fill has to keep the white label legible; a flat opacity
    // over the enabled green did not.
    expect(_contrast(Colors.white, p.primaryDisabled), greaterThan(4.5));
  });
}
