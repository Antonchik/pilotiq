import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pilotiq/src/app.dart';
import 'package:pilotiq/src/domain/catalog.dart';
import 'package:pilotiq/src/materials/explanation_panel.dart';
import 'package:pilotiq/src/materials/materials_models.dart';
import 'package:pilotiq/src/materials/materials_providers.dart';
import 'package:pilotiq/src/materials/materials_repository.dart';
import 'package:pilotiq/src/quiz/practice/practice_screen.dart';

import '../dashboard/dashboard_helpers.dart';
import 'materials_helpers.dart';

void main() {
  group('model', () {
    late SubjectMaterials m;
    setUp(() => m = parseMaterials(fixtureJson(), subject: SubjectId.airLaw));

    test('reads the fixture', () {
      expect(m.subject, SubjectId.airLaw);
      expect(m.materialsVersion, 'fx123456');
      expect(m.legalStateAsOf, DateTime(2026, 10, 1));
      expect(m.topics.map((t) => t.id), ['AL01', 'AL02']);
      expect(m.topics.first.sections.map((s) => s.id), ['AL01-1', 'AL01-2']);
      expect(m.topics.first.title('en'), 'Licences and ratings');
      expect(m.topics.first.title('pl'), 'Licencje i uprawnienia');
      expect(m.explanations, hasLength(8));
      expect(m.explanations[k6]!.status, MaterialStatus.disputed);
      expect(m.explanations[k6]!.disputeNote, isNotNull);
      expect(m.keyOf(Licence.ppla, 'PL010-0001'), k1);
      expect(m.keyOf(Licence.pplh, 'PL010-0001'), k6);
      expect(m.keyOf(Licence.ppla, 'PL010-0002'), isNull);
      final groups = m.refGroups(m.explanations[k1]!.refs);
      expect(groups.single.title, 'Prawo lotnicze');
      expect(groups.single.locs, ['art. 128 ust. 1']);
      expect(m.isEmpty, isFalse);
    });

    test('the position in a topic counts only the keys of the licence', () {
      expect(
        [
          for (final k in [k1, k2, k3, k4, k5, k8])
            m.indexInTopic(Licence.ppla, k),
        ],
        [0, 1, 2, 3, 4, null],
      );
      // SPL has no K1 and K2: K3 is the first one there.
      expect(
        [
          for (final k in [k1, k2, k3, k4, k5, k8])
            m.indexInTopic(Licence.spl, k),
        ],
        [null, null, 0, 1, 2, 3],
      );
      expect(m.indexInTopic(Licence.pplh, k6), 0);
      expect(m.indexInTopic(Licence.bpl, k3), isNull);
    });

    test('outdated keys: parsed, linked, outside the topic orders', () {
      expect(m.outdated, {
        k7: 'Uchylony § 31 rozporządzenia z 2003 r.; obecnie NCO.GEN.105.',
        k9: 'Notatka o zmianie przepisów dla K9.',
      });
      expect(m.keyOf(Licence.pplh, 'PL010-0002'), k7);
      expect(m.explanations.containsKey(k7), isFalse);
      // K7 is listed first in AL01 but has no explanation: no place in the
      // free sample, K1 stays the first one.
      expect(m.topics.first.order.first, k7);
      expect(m.indexInTopic(Licence.ppla, k7), isNull);
      expect(m.indexInTopic(Licence.ppla, k1), 0);
      // K9 has an explanation as well: it counts like any other.
      expect(m.indexInTopic(Licence.pplh, k9), 1);
    });

    test('a malformed "outdated" is skipped with a warning, the rest of the '
        'materials stays', () {
      final json = jsonDecode(fixtureJson()) as Map<String, dynamic>;
      json['outdated'] = ['not', 'an', 'object'];
      final broken = parseMaterials(jsonEncode(json));
      expect(broken.outdated, isEmpty);
      expect(broken.explanations, hasLength(8));
      expect(broken.warnings.single, contains('outdated'));

      json['outdated'] = {
        k7: {'note': 'ok'},
        k9: 'not an object',
        k1: {'note': 42},
      };
      final partly = parseMaterials(jsonEncode(json));
      expect(partly.outdated, {k7: 'ok'});
      expect(partly.warnings, hasLength(2));
      expect(m.warnings, isEmpty);
    });

    test('the repository logs a malformed "outdated" and keeps the '
        'materials', () async {
      final json = jsonDecode(fixtureJson()) as Map<String, dynamic>;
      json['outdated'] = 'broken';
      final logs = <String>[];
      final repo = materialsRepository(
        MaterialsBundle(jsonEncode(json)),
        logs: logs,
      );
      final loaded = await repo.load(SubjectId.airLaw);
      expect(loaded, isNotNull);
      expect(loaded!.explanations, hasLength(8));
      expect(logs.single, contains('outdated'));
    });

    test('an asset without "outdated" still parses', () {
      final json = jsonDecode(fixtureJson()) as Map<String, dynamic>
        ..remove('outdated');
      expect(parseMaterials(jsonEncode(json)).outdated, isEmpty);
    });

    test('question ids of a key', () {
      expect(m.questionIdsOf(Licence.ppla, k3), ['PL010-0003']);
      expect(m.questionIdsOf(Licence.bpl, k3), isEmpty);
    });

    test('records other than verified and disputed are not shown', () {
      final json = fixtureJson().replaceFirst(
        '"status": "verified"',
        '"status": "draft"',
      );
      expect(parseMaterials(json).explanations, hasLength(7));
    });

    test('another subject or schema is rejected', () {
      expect(
        () => parseMaterials(fixtureJson(), subject: SubjectId.meteorology),
        throwsFormatException,
      );
      expect(
        () => parseMaterials('{"schema": 2, "subject": "air_law"}'),
        throwsFormatException,
      );
    });

    test('every subject with a pilot ships a parsable asset', () {
      for (final subject in [
        SubjectId.communications,
        SubjectId.navigation,
        SubjectId.performanceAndPlanning,
        SubjectId.aircraftGeneralKnowledge,
        SubjectId.principlesOfFlight,
        SubjectId.operationalProcedures,
      ]) {
        expect(materialsSubjects, contains(subject), reason: subject.id);
        final real = parseMaterials(
          File(materialsAssetPath(subject)).readAsStringSync(),
          subject: subject,
        );
        expect(real.explanations, isNotEmpty, reason: subject.id);
      }
      expect(materialsSubjects, isNot(contains(SubjectId.humanPerformance)));
    });

    test('study notes are offered only where they exist', () {
      expect(studyNotesSubjects, {SubjectId.airLaw, SubjectId.meteorology});
    });

    test('meteorology ships a real asset and is offered like air law', () {
      expect(materialsSubjects, contains(SubjectId.meteorology));
      final file = File(materialsAssetPath(SubjectId.meteorology));
      expect(file.existsSync(), isTrue);
      final real = parseMaterials(
        file.readAsStringSync(),
        subject: SubjectId.meteorology,
      );
      expect(real.explanations, isNotEmpty);
      // A key of the study notes of air law is not a link of this subject.
      for (final links in real.links.values) {
        for (final id in links.keys) {
          expect(id, startsWith('PL050-'));
          expect(real.explanations.containsKey(links[id]), isTrue);
        }
      }
    });

    test('sources of one document are grouped under its title once', () {
      const refs = [
        MaterialRef(src: 'A', loc: 'pkt 2.8.3'),
        MaterialRef(src: 'B', loc: 'art. 1'),
        MaterialRef(src: 'A', loc: 'pkt 3.4'),
        MaterialRef(src: 'A', loc: 'pkt 2.8.3'),
      ];
      final m = SubjectMaterials.fromJson({
        'schema': 1,
        'subject': 'air_law',
        'materialsVersion': 'x',
        'sources': {
          'A': {'title': 'AC 00-6B', 'kind': 'faa'},
          'B': {'title': 'Prawo lotnicze', 'kind': 'statute'},
        },
        'topics': <Object>[],
        'explanations': <String, Object>{},
        'links': {
          for (final l in ['ppla', 'pplh', 'spl', 'bpl']) l: {},
        },
      });
      final groups = m.refGroups(refs);
      expect([for (final g in groups) g.title], ['AC 00-6B', 'Prawo lotnicze']);
      expect(groups.first.locs, ['pkt 2.8.3', 'pkt 3.4']);
      expect(groups.last.locs, ['art. 1']);
    });

    test('the real asset of the app parses without errors', () {
      final file = File(materialsAssetPath(SubjectId.airLaw));
      expect(file.existsSync(), isTrue);
      final real = parseMaterials(
        file.readAsStringSync(),
        subject: SubjectId.airLaw,
      );
      expect(real.subject, SubjectId.airLaw);
      expect(real.materialsVersion, isNotEmpty);
      // Every link points to a shown explanation or a key of a summary.
      final sectionKeys = {
        for (final t in real.topics)
          for (final s in t.sections) ...s.questionKeys,
      };
      final orderKeys = {for (final t in real.topics) ...t.order};
      final linked = {for (final l in real.links.values) ...l.values};
      expect(real.outdated, isNotEmpty);
      for (final e in real.outdated.entries) {
        expect(linked, contains(e.key));
        expect(real.explanations.containsKey(e.key), isFalse, reason: e.key);
        expect(orderKeys, isNot(contains(e.key)));
        expect(e.value, isNotEmpty, reason: e.key);
      }
      for (final links in real.links.values) {
        for (final key in links.values) {
          expect(
            real.explanations.containsKey(key) ||
                sectionKeys.contains(key) ||
                real.outdated.containsKey(key),
            isTrue,
            reason: key,
          );
        }
      }
    });
  });

  group('repository', () {
    test('reads the asset once and caches it', () async {
      final bundle = MaterialsBundle();
      final repo = materialsRepository(bundle);
      final a = repo.load(SubjectId.airLaw);
      final b = repo.load(SubjectId.airLaw);
      expect(await a, isNotNull);
      expect(identical(await a, await b), isTrue);
      await repo.load(SubjectId.airLaw);
      expect(bundle.materialReads, 1);
    });

    test('a subject without materials reads nothing', () async {
      final bundle = MaterialsBundle();
      final repo = materialsRepository(bundle);
      expect(await repo.load(SubjectId.humanPerformance), isNull);
      expect(bundle.reads, isEmpty);
    });

    test('a missing asset means no materials and is logged', () async {
      final logs = <String>[];
      final repo = materialsRepository(MaterialsBundle.missing(), logs: logs);
      expect(await repo.load(SubjectId.airLaw), isNull);
      expect(logs.single, contains('air_law.json'));
    });

    test('a broken asset means no materials and is logged', () async {
      final logs = <String>[];
      final repo = materialsRepository(
        MaterialsBundle('{"schema": 1, "subject"'),
        logs: logs,
      );
      expect(await repo.load(SubjectId.airLaw), isNull);
      expect(logs, hasLength(1));
    });

    test('small assets are parsed in place, big ones in the background', () {
      expect(materialsBackgroundParseBytes, greaterThan(1000));
    });
  });

  group('start-up', () {
    AppHarness.registerSetUp();

    testWidgets('the app starts without reading the materials; the first '
        'explanation reads them once and they are not read again', (
      tester,
    ) async {
      final h = AppHarness();
      final m = MaterialsHarness();
      await h.seedConfig();
      tester.view.physicalSize = const Size(1080, 2400);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            ...h.overrides,
            materialsRepositoryProvider.overrideWithValue(m.repository),
            randomProviderOverride(),
          ],
          child: const MyApp(),
        ),
      );
      await tester.pumpAndSettle();
      expect(m.bundle.materialReads, 0);

      final navigator = tester.state<NavigatorState>(
        find.byType(Navigator).first,
      );
      Future<void> openPractice() async {
        navigator.push(
          MaterialPageRoute<void>(
            builder: (_) => PracticeScreen(args: learnArgs(Licence.ppla)),
          ),
        );
        await tester.pumpAndSettle();
      }

      await openPractice();
      expect(m.bundle.materialReads, 0, reason: 'nothing answered yet');
      await answerCurrent(tester);
      expect(find.byType(ExplanationPanel), findsOneWidget);
      expect(m.bundle.materialReads, 1);

      // PL010-0002 has no explanation, PL010-0003 has one.
      await nextQuestion(tester);
      await answerCurrent(tester);
      await nextQuestion(tester);
      await answerCurrent(tester);
      expect(find.byType(ExplanationPanel), findsOneWidget);

      navigator.pop();
      await tester.pumpAndSettle();
      await openPractice();
      await answerCurrent(tester);
      expect(m.bundle.materialReads, 1);
    });
  });
}
