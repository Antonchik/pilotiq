import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:pilotiq/src/notifications/providers.dart';
import 'package:pilotiq/src/purchases/purchase_service.dart';

/// Rebuilds the reminder schedule when the app starts, goes to the background
/// (the daily goal may just have been reached; answers also trigger a check
/// by themselves), comes back (a new day, the
/// permission may have changed), when the device language changes and when
/// the Premium entitlement changes (the renewal reminder). The entitlement is
/// followed here, not in the coordinator: a coordinator that nothing listens
/// to is paused by Riverpod together with its own listeners.
class ReminderLifecycleHost extends ConsumerStatefulWidget {
  const ReminderLifecycleHost({super.key, required this.child});

  final Widget child;

  @override
  ConsumerState<ReminderLifecycleHost> createState() =>
      _ReminderLifecycleHostState();
}

class _ReminderLifecycleHostState extends ConsumerState<ReminderLifecycleHost>
    with WidgetsBindingObserver {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    // After the first frame, so that the start-up of the app is not delayed.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _reschedule(force: true);
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  void _reschedule({bool force = false}) => unawaited(
    ref.read(reminderCoordinatorProvider.notifier).reschedule(force: force),
  );

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed ||
        state == AppLifecycleState.paused) {
      _reschedule();
    }
  }

  @override
  void didChangeLocales(List<Locale>? locales) => _reschedule(force: true);

  @override
  Widget build(BuildContext context) {
    ref.listen(entitlementProvider, (previous, next) {
      final before = previous?.value;
      if (before != null && before != next.value) _reschedule();
    });
    return widget.child;
  }
}
