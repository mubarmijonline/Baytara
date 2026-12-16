// Sign in with Apple, and the rule that Google never appears on iOS without it
// (App Store Guideline 4.8, milestone 39).
import 'dart:io';

import 'package:baytara/core/i18n/app_localizations.dart';
import 'package:baytara/core/i18n/locale_controller.dart';
import 'package:baytara/features/auth/application/auth_controller.dart';
import 'package:baytara/features/auth/data/apple_sign_in.dart';
import 'package:baytara/features/auth/data/auth_repository.dart';
import 'package:baytara/features/auth/ui/apple_sign_in_button.dart';
import 'package:baytara/features/auth/ui/google_sign_in_button.dart';
import 'package:baytara/features/auth/ui/sign_in_screen.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

class _Repo implements AuthRepository {
  _Repo(this._appleOn);
  final bool _appleOn;

  @override
  Future<bool> appleEnabled() async => _appleOn;

  @override
  Future<String> googleClientId() async => 'web-client';

  @override
  dynamic noSuchMethod(Invocation i) => throw UnimplementedError('${i.memberName}');
}

class _FakeAuth extends AuthController {
  _FakeAuth(super.ref, this.failure);
  final Object failure;

  @override
  Future<void> signInWithApple() async => throw failure;
}

Widget _app({required bool apple, String google = '', Object? failure}) => ProviderScope(
      overrides: [
        appleSignInEnabledProvider.overrideWith((ref) async => apple),
        googleClientIdProvider.overrideWith((ref) async => google),
        if (failure != null)
          authControllerProvider.overrideWith((ref) => _FakeAuth(ref, failure)),
      ],
      child: const MaterialApp(
        locale: Locale('en'),
        supportedLocales: supportedLocales,
        localizationsDelegates: L10n.localizationsDelegates,
        home: SignInScreen(),
      ),
    );

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));
  tearDown(() => debugDefaultTargetPlatformOverride = null);

  ProviderContainer container({bool apple = true}) {
    final c = ProviderContainer(overrides: [
      authRepositoryProvider.overrideWithValue(_Repo(apple)),
    ]);
    addTearDown(c.dispose);
    return c;
  }

  test('Apple is offered on iOS once the server is set up, and never on Android', () async {
    debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
    expect(await container().read(appleSignInEnabledProvider.future), isTrue);
    expect(await container(apple: false).read(appleSignInEnabledProvider.future), isFalse);
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    expect(await container().read(appleSignInEnabledProvider.future), isFalse);
  });

  test('Google needs Apple beside it on iOS, and nothing on Android', () async {
    debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
    expect(await container(apple: false).read(googleClientIdProvider.future), isEmpty);
    expect(await container().read(googleClientIdProvider.future),
        kGoogleIosClientId.isEmpty ? isEmpty : 'web-client');
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    expect(await container(apple: false).read(googleClientIdProvider.future), 'web-client');
  });

  test('the Google iOS client id and its URL scheme are set together', () {
    final plist = File('ios/Runner/Info.plist').readAsStringSync();
    const suffix = '.apps.googleusercontent.com';
    if (kGoogleIosClientId.isEmpty) {
      expect(plist, isNot(contains('com.googleusercontent.apps')));
    } else {
      expect(kGoogleIosClientId, endsWith(suffix));
      final id = kGoogleIosClientId.substring(0, kGoogleIosClientId.length - suffix.length);
      expect(plist, contains('<string>com.googleusercontent.apps.$id</string>'));
    }
  });

  test('the app is entitled to use it', () {
    expect(File('ios/Runner/Runner.entitlements').readAsStringSync(),
        contains('com.apple.developer.applesignin'));
  });

  testWidgets('Apple first, then Google, then the form, with the address hint',
      (tester) async {
    await tester.pumpWidget(_app(apple: true, google: 'web-client'));
    await tester.pumpAndSettle();
    double top(Finder f) => tester.getTopLeft(f).dy;
    expect(top(find.byType(AppleSignInButton)), lessThan(top(find.byType(GoogleSignInButton))));
    expect(top(find.byType(GoogleSignInButton)), lessThan(top(find.byType(TextField).first)));
    expect(tester.getSize(find.byType(AppleSignInButton)),
        tester.getSize(find.byType(GoogleSignInButton)));
    expect(find.textContaining('Share My Email'), findsOneWidget);
  });

  testWidgets('neither button when neither is set up', (tester) async {
    await tester.pumpWidget(_app(apple: false));
    await tester.pumpAndSettle();
    expect(find.byType(AppleSignInButton), findsNothing);
    expect(find.text('or with email and password'), findsNothing);
  });

  for (final (cancelled, shown) in [(true, findsNothing), (false, findsOneWidget)]) {
    testWidgets('Apple ${cancelled ? 'cancelled says nothing' : 'failing says so'}',
        (tester) async {
      await tester.pumpWidget(_app(
          apple: true, failure: AppleAuthFailure(cancelled: cancelled, reference: '1000')));
      await tester.pumpAndSettle();
      await tester.tap(find.byType(AppleSignInButton));
      await tester.pumpAndSettle();
      expect(find.text('Apple sign-in did not work. Try again. (1000)'), shown);
      expect(tester.widget<AppleSignInButton>(find.byType(AppleSignInButton)).onPressed,
          isNotNull, reason: 'ready to try again');
    });
  }

  testWidgets('what the phone hands back reaches the server call intact', (tester) async {
    const channel = MethodChannel('app.baytara/apple_sign_in');
    final messenger = TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));

    messenger.setMockMethodCallHandler(channel, (_) async => {
          'identityToken': 't', 'authorizationCode': 'c', 'nonce': 'n', 'name': 'Sara',
        });
    final c = await const AppleSignIn().request();
    expect([c.identityToken, c.authorizationCode, c.nonce, c.name], ['t', 'c', 'n', 'Sara']);

    messenger.setMockMethodCallHandler(
        channel, (_) async => throw PlatformException(code: 'cancelled', message: '1001'));
    await expectLater(const AppleSignIn().request(),
        throwsA(isA<AppleAuthFailure>().having((e) => e.cancelled, 'cancelled', isTrue)));
  });
}
