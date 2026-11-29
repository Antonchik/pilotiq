import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pilotiq/src/notifications/fake_notification_service.dart';
import 'package:pilotiq/src/notifications/notification_service.dart';
import 'package:pilotiq/src/notifications/providers.dart';
import 'package:pilotiq/src/notifications/reminder_planner.dart';
import 'package:pilotiq/src/purchases/fake_purchase_service.dart';
import 'package:pilotiq/src/purchases/purchase_service.dart';
import 'package:pilotiq/src/settings/settings_screen.dart';

import 'paywall_helpers.dart';

Finder _key(String k) => find.byKey(Key(k));

void main() {
  PaywallHost.registerSetUp();

  Future<void> pumpSettings(WidgetTester tester, PaywallHost host) async {
    host.configureView(tester);
    await tester.pumpWidget(host.app(home: const SettingsScreen()));
    await tester.pumpAndSettle();
  }

  testWidgets('"Restore purchases" restores and confirms', (tester) async {
    final host = PaywallHost();
    await pumpSettings(tester, host);

    await tester.ensureVisible(_key('settings_restore_purchases'));
    await tester.tap(_key('settings_restore_purchases'));
    await tester.pumpAndSettle();

    expect(host.service.restoreCalls, 1);
    expect(host.service.current.isPremium, isTrue);
    expect(find.text('Premium restored'), findsOneWidget);
  });

  testWidgets('nothing to restore is said plainly', (tester) async {
    final service = FakePurchaseService()..restoreFindsPremium = false;
    await pumpSettings(tester, PaywallHost(service: service));

    await tester.ensureVisible(_key('settings_restore_purchases'));
    await tester.tap(_key('settings_restore_purchases'));
    await tester.pumpAndSettle();
    expect(
      find.text('No active purchases were found for this store account.'),
      findsOneWidget,
    );
  });

  testWidgets('a failed restore offers Retry', (tester) async {
    final service = FakePurchaseService()
      ..restoreError = const PurchaseException(PurchaseFailureKind.network);
    await pumpSettings(tester, PaywallHost(service: service));

    await tester.ensureVisible(_key('settings_restore_purchases'));
    await tester.tap(_key('settings_restore_purchases'));
    await tester.pumpAndSettle();
    expect(
      find.text('No connection. Check your internet and try again.'),
      findsOneWidget,
    );
    service.restoreError = null;
    await tester.tap(find.text('Try again'));
    await tester.pumpAndSettle();
    expect(service.restoreCalls, 2);
    expect(service.current.isPremium, isTrue);
  });

  testWidgets('without store keys the tile is off and says why', (
    tester,
  ) async {
    final service = FakePurchaseService(isAvailable: false);
    await pumpSettings(tester, PaywallHost(service: service));

    await tester.ensureVisible(_key('settings_restore_purchases'));
    expect(
      find.text('Not available in this build of the app.'),
      findsOneWidget,
    );
    await tester.tap(_key('settings_restore_purchases'));
    await tester.pumpAndSettle();
    expect(service.restoreCalls, 0);
  });

  testWidgets('a subscriber sees the end of the period, lifetime does not', (
    tester,
  ) async {
    final service = FakePurchaseService(premium: true)
      ..setEntitlement(
        EntitlementState(isPremium: true, expiresAt: DateTime(2027, 1, 12)),
      );
    await pumpSettings(tester, PaywallHost(service: service));
    expect(find.text('Active until Jan 12, 2027'), findsOneWidget);

    service.setEntitlement(const EntitlementState(isPremium: true));
    await tester.pumpAndSettle();
    expect(find.text('Premium is active'), findsOneWidget);
  });

  testWidgets('the settings say where to cancel a subscription', (
    tester,
  ) async {
    await pumpSettings(tester, PaywallHost());
    await tester.ensureVisible(_key('settings_manage_subscription'));
    expect(
      find.text(
        'To cancel or change a subscription, open the subscriptions of your Google Play account.',
      ),
      findsOneWidget,
    );
  });

  testWidgets('the Premium card opens the paywall', (tester) async {
    final host = PaywallHost(
      service: FakePurchaseService(
        offering: FakePurchaseService.storeLikeOffering,
      ),
    );
    await pumpSettings(tester, host);
    await tester.tap(_key('settings_premium'));
    await tester.pumpAndSettle();
    expect(_key('paywall_plan_lifetime'), findsOneWidget);
  });

  group('renewal reminder switch', () {
    final end = DateTime(2026, 12, 20);

    Future<FakePurchaseService> pumpWith(
      WidgetTester tester,
      EntitlementState state,
    ) async {
      final service = FakePurchaseService()..setEntitlement(state);
      await pumpSettings(tester, PaywallHost(service: service));
      return service;
    }

    testWidgets(
      'shown for an auto-renewing subscription and saves the choice',
      (tester) async {
        final host = PaywallHost(
          service: FakePurchaseService()
            ..setEntitlement(
              EntitlementState(
                isPremium: true,
                expiresAt: end,
                willRenew: true,
              ),
            ),
        );
        await pumpSettings(tester, host);

        await tester.ensureVisible(_key('settings_renewal_reminder'));
        expect(find.text('Renewal reminder'), findsOneWidget);
        expect(
          tester
              .widget<SwitchListTile>(_key('settings_renewal_reminder'))
              .value,
          isTrue,
        );
        await tester.tap(_key('settings_renewal_reminder'));
        await tester.pumpAndSettle();
        expect(
          (await host.repository.loadSettings()).renewalReminderEnabled,
          isFalse,
        );
        expect(
          tester
              .widget<SwitchListTile>(_key('settings_renewal_reminder'))
              .value,
          isFalse,
        );
      },
    );

    testWidgets('hidden for free, lifetime and cancelled subscriptions', (
      tester,
    ) async {
      for (final state in [
        EntitlementState.free,
        const EntitlementState(isPremium: true, willRenew: true),
        EntitlementState(isPremium: true, expiresAt: end),
      ]) {
        await pumpWith(tester, state);
        await tester.ensureVisible(_key('settings_restore_purchases'));
        expect(_key('settings_renewal_reminder'), findsNothing);
      }
    });

    testWidgets('the switch takes effect at once', (tester) async {
      final notifications = FakeNotificationService();
      final host = PaywallHost(
        service: FakePurchaseService()
          ..setEntitlement(
            EntitlementState(isPremium: true, expiresAt: end, willRenew: true),
          ),
      );
      host.configureView(tester);
      await tester.pumpWidget(
        host.app(
          home: const SettingsScreen(),
          extra: [notificationServiceProvider.overrideWithValue(notifications)],
        ),
      );
      await tester.pumpAndSettle();

      await tester.ensureVisible(_key('settings_renewal_reminder'));
      await tester.tap(_key('settings_renewal_reminder'));
      await tester.pumpAndSettle();
      expect(notifications.scheduled, isEmpty);
      expect(notifications.calls, contains('cancel'));

      await tester.tap(_key('settings_renewal_reminder'));
      await tester.pumpAndSettle();
      expect(notifications.scheduled.keys, [renewalReminderId]);
    });

    testWidgets('without the notification permission the subtitle says so', (
      tester,
    ) async {
      final host = PaywallHost(
        service: FakePurchaseService()
          ..setEntitlement(
            EntitlementState(isPremium: true, expiresAt: end, willRenew: true),
          ),
      );
      host.configureView(tester);
      await tester.pumpWidget(
        host.app(
          home: const SettingsScreen(),
          extra: [
            notificationServiceProvider.overrideWithValue(
              FakeNotificationService(
                permission: NotificationPermission.denied,
              ),
            ),
          ],
        ),
      );
      await tester.pumpAndSettle();
      await tester.ensureVisible(_key('settings_renewal_reminder'));
      expect(
        find.text(
          'Notifications are blocked for the app, so no reminders will be shown.',
        ),
        findsWidgets,
      );
      expect(
        find.text("We'll notify you before your subscription renews."),
        findsNothing,
      );
    });
  });
}
