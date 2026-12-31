// Who this phone is registered as, and when (milestone 60).
import 'package:baytara/core/i18n/app_localizations.dart';
import 'package:baytara/core/providers.dart';
import 'package:baytara/core/push/push_client.dart';
import 'package:baytara/core/push/push_controller.dart';
import 'package:baytara/features/account/application/notifications_controller.dart';
import 'package:baytara/features/account/data/notifications_repository.dart';
import 'package:baytara/features/account/ui/notifications_screen.dart';
import 'package:baytara/features/auth/data/auth_dto.dart';
import 'package:baytara/features/auth/domain/session.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

class _Phone implements PushClient {
  _Phone({this.supported = true, this.answer = false, this.allowed = false});

  final calls = <String>[];
  bool answer;
  bool failLogin = false;

  @override
  final bool supported;
  @override
  bool allowed;

  @override
  Future<void> start({
    required void Function() onTap,
    required void Function() onArrive,
    required void Function(bool allowed) onPermission,
  }) async =>
      calls.add('start');

  @override
  Future<void> login(String name) async {
    if (failLogin) throw StateError('no network');
    calls.add('login $name');
  }

  @override
  Future<void> logout() async => calls.add('logout');

  @override
  Future<bool> canAsk() async => true;

  @override
  Future<bool> ask({bool orSettings = false}) async {
    calls.add(orSettings ? 'ask or settings' : 'ask');
    return allowed = answer;
  }
}

class _NoServer implements NotificationsRepository {
  @override
  Future<NotificationsPage> list() async => const NotificationsPage(items: [], unread: 0);

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

AuthUser user(String? pushId, {int id = 5}) => AuthUser(
    id: id, name: 'Vet', email: 'v@x.test', phone: '+201000000000', pushId: pushId);

ProviderContainer open(PushClient phone) {
  final c = ProviderContainer(overrides: [
    pushClientProvider.overrideWithValue(phone),
    notificationsRepositoryProvider.overrideWithValue(_NoServer()),
  ]);
  addTearDown(c.dispose);
  c.listen(pushProvider, (_, _) {});
  return c;
}

Future<void> settle(ProviderContainer c) async {
  await Future<void>.delayed(Duration.zero);
  await c.read(pushProvider.notifier).idle;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  test('the server name is read and survives the cached profile', () {
    final u = authUserFromJson({'id': 1, 'push_id': 'abc'});
    expect(u.pushId, 'abc');
    expect(authUserFromJson(authUserToJson(u)).pushId, 'abc');
    expect(authUserFromJson({'id': 1}).pushId, isNull);
  });

  test('signing in registers under the server name and asks once', () async {
    final phone = _Phone(answer: true);
    final c = open(phone);
    c.read(sessionProvider.notifier).signedIn(user('abc'));
    await settle(c);
    expect(phone.calls, ['start', 'login abc', 'ask']);
    expect(c.read(pushProvider), PushStatus.on);

    // The cached profile and then /auth/me both report the same person.
    c.read(sessionProvider.notifier).signedIn(user('abc'));
    await settle(c);
    expect(phone.calls.length, 3);
  });

  test('a refusal is not asked again on the next start', () async {
    final first = open(_Phone());
    first.read(sessionProvider.notifier).signedIn(user('abc'));
    await settle(first);
    expect(first.read(pushProvider), PushStatus.blocked);

    final phone = _Phone();
    final c = open(phone);
    c.read(sessionProvider.notifier).signedIn(user('abc'));
    await settle(c);
    expect(phone.calls, ['start', 'login abc']);
    expect(c.read(pushProvider), PushStatus.blocked);
  });

  test('someone who never signs in is never registered', () async {
    final phone = _Phone();
    final c = open(phone);
    c.read(sessionProvider.notifier).signedOut();
    await settle(c);
    expect(phone.calls, isEmpty);
  });

  test('signing out unregisters, after the sign-in before it', () async {
    final phone = _Phone(allowed: true);
    final c = open(phone);
    c.read(sessionProvider.notifier).signedIn(user('abc'));
    await Future<void>.delayed(Duration.zero);
    c.read(sessionProvider.notifier).signedOut();
    await settle(c);
    expect(phone.calls, ['start', 'login abc', 'logout']);
    expect(c.read(pushProvider), PushStatus.unavailable);
    expect(await c.read(secureStoreProvider).pushRegistered, isFalse);
  });

  test('a session that ended while the app was closed is unregistered', () async {
    FlutterSecureStorage.setMockInitialValues({'baytara_push_registered': '1'});
    final phone = _Phone();
    final c = open(phone);
    c.read(sessionProvider.notifier).signedOut();
    await settle(c);
    expect(phone.calls, ['start', 'logout']);
  });

  test('a new name after a password change replaces the old one', () async {
    final phone = _Phone(allowed: true);
    final c = open(phone);
    c.read(sessionProvider.notifier).signedIn(user('old'));
    await settle(c);
    c.read(sessionProvider.notifier).signedIn(user('new'));
    await settle(c);
    expect(phone.calls, ['start', 'login old', 'login new']);
  });

  test('no name from the server, or an iPhone, does nothing', () async {
    for (final phone in [_Phone(), _Phone(supported: false)]) {
      final c = open(phone);
      c.read(sessionProvider.notifier).signedIn(user(phone.supported ? null : 'abc'));
      await settle(c);
      expect(phone.calls, isEmpty);
      expect(c.read(pushProvider), PushStatus.unavailable);
    }
  });

  test('a failure is swallowed and the next change still works', () async {
    final phone = _Phone(allowed: true)..failLogin = true;
    final c = open(phone);
    c.read(sessionProvider.notifier).signedIn(user('abc'));
    await settle(c);
    expect(c.read(pushProvider), PushStatus.unavailable);
    phone.failLogin = false;
    c.read(sessionProvider.notifier).signedIn(user('abc'));
    await settle(c);
    expect(c.read(pushProvider), PushStatus.on);
  });

  for (final (lang, scale) in [('ar', 1.0), ('en', 1.0), ('ar', 2.0)]) {
    testWidgets('the off notice shows, turns on and goes ($lang, text x$scale)', (t) async {
      t.view.physicalSize = const Size(320, 640);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.reset);
      final phone = _Phone();
      final c = open(phone);
      c.read(sessionProvider.notifier).signedIn(user('abc'));
      await t.pumpWidget(UncontrolledProviderScope(
        container: c,
        child: MaterialApp(
          locale: Locale(lang),
          localizationsDelegates: L10n.localizationsDelegates,
          supportedLocales: L10n.supportedLocales,
          home: MediaQuery(
            data: MediaQueryData(size: const Size(320, 640), textScaler: TextScaler.linear(scale)),
            child: const NotificationsScreen(),
          ),
        ),
      ));
      await t.pump(const Duration(milliseconds: 50));
      await t.pump(const Duration(milliseconds: 50));
      expect(t.takeException(), isNull);
      final button = find.byType(FilledButton);
      expect(button, findsOneWidget);
      phone.answer = true;
      await t.ensureVisible(button);
      await t.pump();
      await t.tap(button);
      await t.pump(const Duration(milliseconds: 50));
      expect(phone.calls.last, 'ask or settings');
      expect(find.byType(FilledButton), findsNothing);
      c.read(sessionProvider.notifier).signedOut(); // stops the bell's timer
      await t.pump();
    });
  }
}
