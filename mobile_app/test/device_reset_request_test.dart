// The sign-in refusal for the device limit lets the person ask for a reset without a
// session, using the token the refusal carried (client, 2026-12-19).
import 'package:baytara/core/i18n/app_localizations.dart';
import 'package:baytara/core/network/api_error.dart';
import 'package:baytara/features/auth/application/auth_controller.dart';
import 'package:baytara/features/auth/data/auth_dto.dart';
import 'package:baytara/features/auth/ui/devices_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

class _FakeAuth extends AuthController {
  _FakeAuth(super.ref, this.answer);
  final Object answer;
  final calls = <(String, String?)>[];

  @override
  Future<DeviceSwapRequest> requestDeviceReset({required String token, String? reason}) async {
    calls.add((token, reason));
    if (answer is DeviceSwapRequest) return answer as DeviceSwapRequest;
    throw answer;
  }
}

Map<String, dynamic> _refusal({Map<String, dynamic>? pending, String? token = 'tok-1'}) => {
      'error': 'device_limit_reached',
      'max_devices': 2,
      'devices': [
        {'id': 1, 'device_id': 'a', 'label': 'Mozilla/5.0 (Linux; Android 10; K)', 'last_seen': null},
        {'id': 2, 'device_id': 'b', 'label': 'Mozilla/5.0 (Linux; Android 10; K)', 'last_seen': null},
      ],
      'request_token': ?token,
      'reset_request': pending,
    };

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  test('the refusal is read with its token and any waiting request', () {
    final list = DeviceList.fromJson(_refusal(pending: {'id': 4, 'status': 'pending'}));
    expect(list.requestToken, 'tok-1');
    expect(list.swapRequest?.isPending, isTrue);
    expect(DeviceList.fromJson(_refusal(token: null)).requestToken, isNull);
  });

  Future<_FakeAuth> pump(WidgetTester tester, Map<String, dynamic> refusal, Object answer) async {
    _FakeAuth? fake;
    await tester.pumpWidget(ProviderScope(
      overrides: [authControllerProvider.overrideWith((ref) => fake ??= _FakeAuth(ref, answer))],
      child: MaterialApp(
        locale: const Locale('en'),
        supportedLocales: const [Locale('ar'), Locale('en')],
        localizationsDelegates: const [
          L10n.delegate,
          GlobalMaterialLocalizations.delegate,
          GlobalWidgetsLocalizations.delegate,
          GlobalCupertinoLocalizations.delegate,
        ],
        home: DevicesScreen(initial: DeviceList.fromJson(refusal), blocking: true),
      ),
    ));
    await tester.pumpAndSettle();
    // The screen reads the controller only when it acts, so make it exist for the test.
    final container = ProviderScope.containerOf(tester.element(find.byType(DevicesScreen)));
    return container.read(authControllerProvider) as _FakeAuth;
  }

  testWidgets('sends the request with the token and says it was sent', (tester) async {
    final fake = await pump(tester, _refusal(),
        const DeviceSwapRequest(id: 4, status: 'pending'));
    await tester.enterText(find.byType(TextField), 'my own phone');
    await tester.tap(find.text('Send a request to the team'));
    await tester.pumpAndSettle();
    expect(fake.calls, [('tok-1', 'my own phone')]);
    expect(find.textContaining('Once they approve it, sign in again'), findsOneWidget);
    expect(find.text('Send a request to the team'), findsNothing);
  });

  testWidgets('a request already waiting is shown, not offered again', (tester) async {
    await pump(tester, _refusal(pending: {'id': 4, 'status': 'pending'}),
        const DeviceSwapRequest(id: 4, status: 'pending'));
    expect(find.textContaining('Once they approve it, sign in again'), findsOneWidget);
    expect(find.text('Send a request to the team'), findsNothing);
  });

  testWidgets('a freed slot says to sign in again', (tester) async {
    await pump(tester, _refusal(),
        const ApiException(code: ApiErrorCode.notAtLimit, statusCode: 409));
    await tester.tap(find.text('Send a request to the team'));
    await tester.pumpAndSettle();
    expect(find.textContaining('sign in again now'), findsOneWidget);
  });

  testWidgets('an older server without a token shows no request', (tester) async {
    await pump(tester, _refusal(token: null), const DeviceSwapRequest(id: 1, status: 'pending'));
    expect(find.text('Send a request to the team'), findsNothing);
  });
}
