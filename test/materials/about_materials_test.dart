import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pilotiq/src/about/about.dart';

import 'materials_helpers.dart';

/// The About screen states the disclaimer of the study materials. The legal
/// state date differs by subject, so it is shown per subject on the study
/// notes, not here; the About screen does not read any materials asset.
void main() {
  MaterialsHarness.registerSetUp();

  for (final (locale, disclaimer) in [
    (
      const Locale('pl'),
      'Materiały nie zastępują szkolenia w ATO/DTO ani aktualnych przepisów.',
    ),
    (
      const Locale('en'),
      'The materials do not replace training at an ATO/DTO or the current '
          'regulations.',
    ),
  ]) {
    testWidgets('${locale.languageCode}: disclaimer, no single date', (
      tester,
    ) async {
      final h = MaterialsHarness();
      await h.pump(tester, const AboutScreen(), locale: locale);
      final block = find.byKey(const Key('about_materials'));
      await tester.scrollUntilVisible(block, 200);
      expect(
        find.descendant(of: block, matching: find.text(disclaimer)),
        findsOneWidget,
      );
      expect(find.textContaining('01.10.2026'), findsNothing);
      expect(h.bundle.materialReads, 0);
    });
  }
}
