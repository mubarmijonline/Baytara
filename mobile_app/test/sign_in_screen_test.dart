// Sign-in: Google above the form, a language switch that needs no account, and a Google
// failure that says something while a cancel stays silent (client, 2026-12-14).
import 'package:baytara/core/i18n/app_localizations.dart';
import 'package:baytara/core/i18n/language_button.dart';
import 'package:baytara/core/i18n/locale_controller.dart';
import 'package:baytara/core/network/api_error.dart';
import 'package:baytara/features/auth/application/auth_controller.dart';
import 'package:baytara/features/auth/ui/google_sign_in_button.dart';
import 'package:baytara/features/auth/ui/sign_in_screen.dart';
import 'package:baytara/features/onboarding/ui/onboarding_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_sign_in/google_sign_in.dart';

class _FakeAuth extends AuthController {
  _FakeAuth(super.ref, {this.google, this.password});
  final Object? google;
  final Object? password;

  @override
  Future<void> signInWithGoogle({required String serverClientId}) async => throw google!;

  @override
  Future<void> login({required String email, required String password}) async =>
      throw this.password!;
}

Widget _app(Widget home, {String clientId = 'web-client', Object? google, Object? password}) =>
    ProviderScope(
      overrides: [
        googleClientIdProvider.overrideWith((ref) async => clientId),
        authControllerProvider
            .overrideWith((ref) => _FakeAuth(ref, google: google, password: password)),
      ],
      child: Consumer(
        builder: (_, ref, _) => MaterialApp(
          locale: ref.watch(localeProvider),
          supportedLocales: supportedLocales,
          localizationsDelegates: const [
            L10n.delegate,
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          home: home,
        ),
      ),
    );

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({'baytara_lang': 'en'}));

  GoogleSignInException error(GoogleSignInExceptionCode code, [String? description]) =>
      GoogleSignInException(code: code, description: description);

  testWidgets('Google sits above the email form', (tester) async {
    await tester.pumpWidget(_app(const SignInScreen()));
    await tester.pumpAndSettle();
    expect(find.text('or with email and password'), findsOneWidget);
    expect(tester.getBottomLeft(find.byType(GoogleSignInButton)).dy,
        lessThan(tester.getTopLeft(find.byType(TextField).first).dy));
  });

  testWidgets('no client id, no Google button and no divider', (tester) async {
    await tester.pumpWidget(_app(const SignInScreen(), clientId: ''));
    await tester.pumpAndSettle();
    expect(find.byType(GoogleSignInButton), findsNothing);
    expect(find.text('or with email and password'), findsNothing);
    expect(find.byType(TextField), findsNWidgets(2));
  });

  testWidgets('the create-account tab has the fuller form', (tester) async {
    await tester.pumpWidget(_app(const SignInScreen()));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Create account'));
    await tester.pumpAndSettle();
    expect(find.byType(TextField), findsNWidgets(4));
  });

  testWidgets('a refused password points a Google account at the Google button', (tester) async {
    await tester.pumpWidget(_app(const SignInScreen(),
        password: const ApiException(
            code: ApiErrorCode.invalidCredentials, statusCode: 401)));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).first, 'vet@example.com');
    await tester.enterText(find.byType(TextField).last, 'secret12');
    await tester.tap(find.widgetWithText(FilledButton, 'Sign in'));
    await tester.pumpAndSettle();
    expect(find.textContaining('use Continue with Google'), findsOneWidget);
  });

  testWidgets('a Google failure is explained, with its reference', (tester) async {
    await tester.pumpWidget(_app(const SignInScreen(),
        google: GoogleAuthFailure.from(error(
            GoogleSignInExceptionCode.canceled, '[16] Account reauth failed.'))));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(GoogleSignInButton));
    await tester.pumpAndSettle();
    expect(find.text('Google sign-in did not work. Try again. (16)'), findsOneWidget);
  });

  testWidgets('backing out of the account chooser says nothing', (tester) async {
    await tester.pumpWidget(_app(const SignInScreen(),
        google: GoogleAuthFailure.from(error(GoogleSignInExceptionCode.canceled,
            'activity is cancelled by the user.'))));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(GoogleSignInButton));
    await tester.pumpAndSettle();
    expect(find.textContaining('did not work'), findsNothing);
  });

  test('Google failures are told apart', () {
    GoogleFailure of(GoogleSignInExceptionCode c, [String? d]) =>
        GoogleAuthFailure.from(error(c, d)).reason;
    expect(of(GoogleSignInExceptionCode.canceled), GoogleFailure.cancelled);
    expect(of(GoogleSignInExceptionCode.unknownError, 'No credential available: none'),
        GoogleFailure.noAccount);
    expect(
        of(GoogleSignInExceptionCode.unknownError,
            'No credential available: [28444] Developer console is not set up correctly.'),
        GoogleFailure.failed);
    expect(of(GoogleSignInExceptionCode.clientConfigurationError), GoogleFailure.failed);
  });

  testWidgets('the tour switches language without an account', (tester) async {
    FlutterSecureStorage.setMockInitialValues({});
    await tester.pumpWidget(_app(const OnboardingScreen()));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Veterinary learning in Arabic'), findsNothing);
    await tester.tap(find.byType(LanguageButton));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Veterinary learning in Arabic'), findsOneWidget);
    expect(find.text('العربية'), findsOneWidget, reason: 'offers the way back');
  });
}
