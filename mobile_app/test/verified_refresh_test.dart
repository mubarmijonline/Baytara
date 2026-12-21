// "My account" kept offering to verify an account the server had already verified, until a
// restart (client, 2026-12-21). Opening it now asks the server who the user is.
import 'package:baytara/core/providers.dart';
import 'package:baytara/features/auth/application/auth_controller.dart';
import 'package:baytara/features/auth/data/auth_repository.dart';
import 'package:baytara/features/auth/domain/session.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

class _Repo implements AuthRepository {
  _Repo(this.user);
  final AuthUser user;
  int calls = 0;

  @override
  Future<AuthUser> me() async {
    calls++;
    return user;
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  test('refreshUser replaces a stale unverified session with the server answer', () async {
    const stale = AuthUser(id: 5, name: 'Vet', email: 'v@x.test', phone: '+201000000000');
    const fresh = AuthUser(
        id: 5, name: 'Vet', email: 'v@x.test', phone: '+201000000000', isBaytarian: true);
    final repo = _Repo(fresh);
    final container = ProviderContainer(overrides: [authRepositoryProvider.overrideWithValue(repo)]);
    addTearDown(container.dispose);
    container.read(sessionProvider.notifier).signedIn(stale);

    await container.read(authControllerProvider).refreshUser();

    final session = container.read(sessionProvider);
    expect(session, isA<SessionSignedIn>());
    expect((session as SessionSignedIn).user.isBaytarian, isTrue);
    expect(repo.calls, 1);
    expect(await container.read(secureStoreProvider).cachedUser, contains('"is_baytarian":true'));
  });

  test('refreshUser does nothing when signed out', () async {
    final repo = _Repo(const AuthUser(id: 1, name: 'A', email: 'a@x.test'));
    final container = ProviderContainer(overrides: [authRepositoryProvider.overrideWithValue(repo)]);
    addTearDown(container.dispose);
    container.read(sessionProvider.notifier).signedOut();
    await container.read(authControllerProvider).refreshUser();
    expect(repo.calls, 0);
  });
}
