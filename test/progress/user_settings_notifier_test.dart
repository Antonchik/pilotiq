import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pilotiq/src/progress/progress_repository.dart';
import 'package:pilotiq/src/progress/providers.dart';
import 'package:pilotiq/src/progress/user_settings.dart';

import 'helpers.dart';

/// Saves slowly, so that two changes overlap.
class _SlowRepository extends ProgressRepository {
  @override
  Future<void> saveSettings(
    UserSettings settings, {
    bool themeChosen = false,
  }) async {
    await Future<void>.delayed(const Duration(milliseconds: 20));
    return super.saveSettings(settings, themeChosen: themeChosen);
  }
}

void main() {
  late Directory dir;

  setUp(() async => dir = await initTempHive());
  tearDown(() => disposeTempHive(dir));

  test(
    'overlapping changes of different fields do not overwrite each other',
    () async {
      final repository = _SlowRepository();
      final container = ProviderContainer(
        overrides: [progressRepositoryProvider.overrideWithValue(repository)],
      );
      addTearDown(container.dispose);
      await container.read(userSettingsProvider.future);
      final notifier = container.read(userSettingsProvider.notifier);

      await Future.wait([
        notifier.change((s) => s.copyWith(dailyGoal: 40)),
        notifier.change(
          (s) => s.copyWith(themeMode: AppThemeMode.dark),
          themeChosen: true,
        ),
      ]);

      for (final s in [
        container.read(userSettingsProvider).value!,
        await repository.loadSettings(),
      ]) {
        expect(s.dailyGoal, 40);
        expect(s.themeMode, AppThemeMode.dark);
      }
    },
  );

  test('a failed change does not block the next one', () async {
    final container = ProviderContainer(
      overrides: [
        progressRepositoryProvider.overrideWithValue(ProgressRepository()),
      ],
    );
    addTearDown(container.dispose);
    await container.read(userSettingsProvider.future);
    final notifier = container.read(userSettingsProvider.notifier);

    await expectLater(
      notifier.change((_) => throw StateError('boom')),
      throwsStateError,
    );
    await notifier.change((s) => s.copyWith(dailyGoal: 40));
    expect(container.read(userSettingsProvider).value!.dailyGoal, 40);
  });
}
