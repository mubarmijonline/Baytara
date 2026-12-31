// When this phone may receive notifications, and whose (milestone 60).
//
// The phone registers under the `push_id` the server gives the signed-in user, never under
// the account number: OneSignal takes any name a phone gives it, so a guessable one would let
// somebody read another account's notifications.
//
// Someone who never signs in is never registered. Signing out unregisters, and so does a
// session that ended while the app was closed: the next start finds the note left in storage.
//
// Everything here is best effort. A failure leaves the bell inside the app, which is polled
// from our own server and does not depend on any of this.
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/account/application/notifications_controller.dart';
import '../../features/auth/domain/session.dart';
import '../../router/app_router.dart';
import '../providers.dart';
import 'push_client.dart';

final pushClientProvider = Provider<PushClient>((ref) => const OneSignalClient());

enum PushStatus {
  /// Signed out, an iPhone, or the server has push switched off. Nothing to offer.
  unavailable,

  /// Registered, but the phone does not allow notifications.
  blocked,
  on,
}

class PushController extends Notifier<PushStatus> {
  bool _started = false;
  String? _name;

  /// One at a time and in order: a sign-out that overtook the sign-in before it would leave
  /// the phone registered to somebody who has left.
  Future<void> _queue = Future.value();

  PushClient get _client => ref.read(pushClientProvider);

  @override
  PushStatus build() {
    if (!_client.supported) return PushStatus.unavailable;
    ref.listen(sessionProvider, (_, session) => _follow(session));
    final session = ref.read(sessionProvider);
    Future.microtask(() => _follow(session));
    return PushStatus.unavailable;
  }

  /// Settles once everything asked for so far is done.
  @visibleForTesting
  Future<void> get idle => _queue;

  void _follow(SessionState session) {
    switch (session) {
      case SessionRestoring():
        return;
      case SessionSignedOut():
        _then(_leave);
      case SessionSignedIn(:final user):
        final name = user.pushId;
        // Absent from a profile cached by an older version; /auth/me follows with it.
        if (name != null && name.isNotEmpty) _then(() => _join(name));
    }
  }

  void _then(Future<void> Function() job) {
    _queue = _queue.then((_) => job()).catchError((Object e) {
      debugPrint('push: ${e.runtimeType}');
    });
  }

  Future<void> _start() async {
    if (_started) return;
    await _client.start(
      onTap: _open,
      onArrive: () => ref.read(notificationsProvider.notifier).refresh(),
      onPermission: (allowed) {
        if (_name != null) state = allowed ? PushStatus.on : PushStatus.blocked;
      },
    );
    _started = true;
  }

  Future<void> _join(String name) async {
    if (name == _name) return;
    final store = ref.read(secureStoreProvider);
    // Noted first: if the app dies halfway, the next signed-out start still cleans up.
    await store.setPushRegistered(true);
    await _start();
    await _client.login(name);
    _name = name;

    // Asked once per install. After that it is the person's decision, and the notifications
    // screen has the button.
    if (!_client.allowed && !await store.pushAsked && await _client.canAsk()) {
      await store.markPushAsked();
      await _client.ask();
    }
    state = _client.allowed ? PushStatus.on : PushStatus.blocked;
  }

  Future<void> _leave() async {
    state = PushStatus.unavailable;
    _name = null;
    final store = ref.read(secureStoreProvider);
    if (!await store.pushRegistered) return;
    await _start();
    await _client.logout();
    await store.setPushRegistered(false);
  }

  void _open() {
    if (ref.read(sessionProvider) is! SessionSignedIn) return;
    ref.read(notificationsProvider.notifier).refresh();
    final router = ref.read(routerProvider);
    if (router.routerDelegate.currentConfiguration.uri.path != kNotificationsPath) {
      router.push(kNotificationsPath);
    }
  }

  /// The button on the notifications screen.
  Future<void> turnOn() async {
    try {
      final allowed = await _client.ask(orSettings: true);
      if (_name != null) state = allowed ? PushStatus.on : PushStatus.blocked;
    } catch (e) {
      debugPrint('push: ${e.runtimeType}');
    }
  }
}

const kNotificationsPath = '/account/notifications';

final pushProvider = NotifierProvider<PushController, PushStatus>(PushController.new);
