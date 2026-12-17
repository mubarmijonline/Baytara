// On iOS Baytara is a reader app (App Store Guideline 3.1.3(a), milestone 38): the viewer's
// own content plus the free content, and no trace of anything for sale.
//
// App Review found "paid digital content" in three builds running. Each test here is one way
// it could come back.
import 'dart:convert';
import 'dart:io';

import 'package:baytara/core/access/access.dart';
import 'package:baytara/core/i18n/app_localizations.dart';
import 'package:baytara/core/network/api_error.dart';
import 'package:baytara/core/network/dio_client.dart';
import 'package:baytara/core/storage/device_id.dart';
import 'package:baytara/core/storage/secure_store.dart';
import 'package:baytara/core/store/store_rules.dart';
import 'package:baytara/features/account/data/notifications_repository.dart';
import 'package:baytara/features/auth/domain/session.dart';
import 'package:baytara/features/catalogue/application/catalogue_providers.dart';
import 'package:baytara/features/catalogue/data/catalogue_repository.dart';
import 'package:baytara/features/catalogue/ui/course_detail_screen.dart';
import 'package:baytara/features/catalogue/ui/courses_screen.dart';
import 'package:baytara/features/catalogue/ui/home_screen.dart';
import 'package:baytara/features/learning/application/learning_providers.dart';
import 'package:baytara/features/learning/data/learning_repository.dart';
import 'package:baytara/router/guards.dart';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

class _FakeStorage extends FlutterSecureStorage {
  _FakeStorage() : super();
  final Map<String, String> values = {};

  @override
  Future<String?> read({required String key, dynamic iOptions, dynamic aOptions,
      dynamic lOptions, dynamic wOptions, dynamic mOptions, dynamic webOptions}) async =>
      values[key];

  @override
  Future<void> write({required String key, required String? value, dynamic iOptions,
      dynamic aOptions, dynamic lOptions, dynamic wOptions, dynamic mOptions,
      dynamic webOptions}) async {
    if (value != null) values[key] = value;
  }

  @override
  Future<void> delete({required String key, dynamic iOptions, dynamic aOptions,
      dynamic lOptions, dynamic wOptions, dynamic mOptions, dynamic webOptions}) async {
    values.remove(key);
  }
}

Map<String, dynamic> _course(int id, String title, {double price = 0, bool? owned}) => {
      'id': id, 'title': title, 'slug': 'c$id', 'price': price, 'currency': 'EGP',
      'access_type': price > 0 ? 'baytarian' : 'free', 'is_paid': price > 0,
      'access_days': 180, 'owned': ?owned,
      'videos': [_video(id * 10, 'درس $title', price: price)..remove('can_play')],
    };

Map<String, dynamic> _video(int id, String title, {double price = 0, bool canPlay = true}) => {
      'id': id, 'title': title, 'price': price, 'currency': 'EGP', 'has_video': true,
      'access_type': price > 0 ? 'baytarian' : 'free', 'is_paid': price > 0,
      'can_play': canPlay,
    };

/// Deliberately a server that ignores `reader=1` and returns the whole catalogue, so what
/// these tests prove is the app's own half.
class _Api implements HttpClientAdapter {
  final List<RequestOptions> asked = [];

  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<List<int>>? requestStream,
      Future<void>? cancelFuture) async {
    asked.add(options);
    final body = switch (options.path) {
      '/courses' => {
          'courses': [
            _course(1, 'دورة مجانية'),
            _course(2, 'دورة اشتريتها', price: 990, owned: true),
            _course(3, 'دورة للبيع', price: 590),
          ],
          'total': 3, 'page': 1, 'pages': 1,
        },
      '/courses/c1' => {'course': _course(1, 'دورة مجانية')},
      '/courses/c2' => {'course': _course(2, 'دورة اشتريتها', price: 990, owned: true)},
      '/courses/c3' => {'course': _course(3, 'دورة للبيع', price: 590)},
      '/videos' => {
          'videos': [
            _video(1, 'فيديو مجاني', canPlay: false),
            _video(2, 'فيديو اشتريته', price: 100),
            _video(3, 'فيديو للبيع', price: 100, canPlay: false),
          ],
          'total': 3, 'page': 1, 'pages': 1,
        },
      '/videos/3' => {'video': _video(3, 'فيديو للبيع', price: 100, canPlay: false)},
      '/categories' => {'categories': []},
      '/instructors' => {'instructors': []},
      '/enrollments' => {'enrollments': []},
      '/settings' => {
          'settings': {
            'home': {
              'cta_title': 'ابدأ رحلة تعلّمك اليوم',
              'cta_subtitle': 'وصول غير محدود لكل الدورات · إلغاء في أي وقت.',
            },
            'business': {'title': 'استثمر في نمو فريقك الطبي', 'primary_cta': 'اطلب عرضاً'},
          },
        },
      '/notifications' => {
          'notifications': [
            {'id': 1, 'type': 'payment_approved', 'title': 'تم قبول دفعتك', 'is_read': false},
            {'id': 2, 'type': 'baytarian_approved', 'title': 'تم توثيق حسابك', 'is_read': false},
          ],
          'unread': 2,
        },
      _ => <String, dynamic>{},
    };
    return ResponseBody.fromString(jsonEncode(body), 200,
        headers: {Headers.contentTypeHeader: [Headers.jsonContentType]});
  }

  @override
  void close({bool force = false}) {}
}

const _vetWithoutPhone =
    AuthUser(id: 7, name: 'Sara Vet', email: 's@b.c', isBaytarian: true);

class _SignedIn extends SessionController {
  @override
  SessionState build() => const SessionSignedIn(_vetWithoutPhone);
}

(ApiClient, _Api) _client() {
  final store = SecureStore(storage: _FakeStorage());
  final api = _Api();
  final client = ApiClient(
    store: store,
    deviceId: DeviceIdProvider(store),
    currentLanguage: () => 'ar',
    onSignOut: (_) {},
    baseUrl: 'https://example.test/api/v1',
  );
  client.raw.httpClientAdapter = api;
  return (client, api);
}

Widget _app(Widget home) {
  final (client, _) = _client();
  return ProviderScope(
    overrides: [
      catalogueRepositoryProvider.overrideWithValue(CatalogueRepository(client: client)),
      learningRepositoryProvider.overrideWithValue(LearningRepository(client: client)),
      sessionProvider.overrideWith(_SignedIn.new),
    ],
    child: MaterialApp(
      locale: const Locale('ar'),
      localizationsDelegates: L10n.localizationsDelegates,
      supportedLocales: L10n.supportedLocales,
      home: home,
    ),
  );
}

/// Runs [body] as an iPhone. The override is cleared inside the test because the widget
/// test binding checks it before tearDown runs.
void _testOnIos(String name, Future<void> Function(WidgetTester) body) =>
    testWidgets(name, (tester) async {
      tester.view.physicalSize = const Size(1200, 9000);
      addTearDown(tester.view.reset);
      debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
      try {
        await body(tester);
      } finally {
        debugDefaultTargetPlatformOverride = null;
      }
    });

void _expectNothingForSale() {
  for (final text in ['990', '590', 'EGP', 'شراء', 'للبيع', 'إلغاء في أي وقت',
      'استثمر', 'baytara.app', 'غير متاح داخل التطبيق', '180']) {
    expect(find.textContaining(text), findsNothing, reason: text);
  }
}

void main() {
  tearDown(() => debugDefaultTargetPlatformOverride = null);

  group('the catalogue', () {
    setUp(() => debugDefaultTargetPlatformOverride = TargetPlatform.iOS);

    test('asks for the viewer\'s own content, and drops what the server should have', () async {
      final (client, api) = _client();
      final repo = CatalogueRepository(client: client);

      final courses = await repo.courses(const CourseQuery());
      expect(courses.items.map((c) => c.id), [1, 2]);
      expect(courses.total, 2, reason: 'a count of 3 would say something is missing');
      final videos = await repo.videos(const VideoQuery());
      expect(videos.items.map((v) => v.id), [1, 2]);
      expect((await repo.platformVideos()).map((v) => v.id), [1, 2]);
      await repo.categories();
      await repo.instructors();
      expect(api.asked.every((r) => r.queryParameters['reader'] == 1), isTrue);
    });

    test('a paid page that is not the viewer\'s does not exist', () async {
      final (client, _) = _client();
      final repo = CatalogueRepository(client: client);
      final notFound = throwsA(isA<ApiException>()
          .having((e) => e.code, 'code', ApiErrorCode.notFound));
      await expectLater(repo.course('c3'), notFound);
      await expectLater(repo.video(3), notFound);
      expect((await repo.course('c2')).owned, isTrue);
    });

    test('payment notifications are left out, and out of the badge', () async {
      final (client, _) = _client();
      final page = await NotificationsRepository(client: client).list();
      expect(page.items.map((n) => n.id), [2]);
      expect(page.unread, 1);
    });
  });

  test('Android still gets the whole catalogue', () async {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    final (client, api) = _client();
    final repo = CatalogueRepository(client: client);
    expect((await repo.courses(const CourseQuery())).items, hasLength(3));
    expect((await repo.video(3)).id, 3);
    expect((await NotificationsRepository(client: client).list()).unread, 2);
    expect(api.asked.any((r) => r.queryParameters.containsKey('reader')), isFalse);
  });

  test('the sales pages send everyone home on iOS, signed in or not', () {
    for (final path in ['/pricing', '/bundles', '/business', '/business/request',
        '/account/payments', '/paths/x']) {
      for (final session in [
        const SessionSignedOut(),
        const SessionSignedIn(_vetWithoutPhone),
      ]) {
        debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
        expect(guardRedirect(session: session, location: path), Routes.home, reason: path);
        debugDefaultTargetPlatformOverride = TargetPlatform.android;
        expect(guardRedirect(session: session, location: path), isNot(Routes.home),
            reason: path);
      }
    }
  });

  test('a phone number is asked for on Android and optional on iOS', () {
    const session = SessionSignedIn(_vetWithoutPhone);
    debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
    expect(guardRedirect(session: session, location: '/learn/1/2'), isNull);
    expect(AccessState.resolve(session: session, tier: AccessTier.free).isOpen, isTrue);
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    expect(guardRedirect(session: session, location: '/learn/1/2'),
        startsWith(Routes.phoneGate));
  });

  _testOnIos('home has no price, offer or subscription copy', (tester) async {
    await tester.pumpWidget(_app(const HomeScreen()));
    await tester.pumpAndSettle();
    // The cards ask for the progress bars once they are on screen, one request later.
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('دورة اشتريتها'), findsOneWidget);
    expect(find.text('فيديو اشتريته'), findsWidgets);
    expect(find.text('ابدأ رحلة تعلّمك اليوم'), findsOneWidget);
    _expectNothingForSale();
  });

  _testOnIos('the courses tab marks an owned course as the viewer\'s', (tester) async {
    await tester.pumpWidget(_app(const CoursesScreen()));
    await tester.pumpAndSettle();
    expect(find.text('دورة مجانية'), findsOneWidget);
    expect(find.text('من دوراتك'), findsOneWidget);
    _expectNothingForSale();
  });

  for (final slug in ['c1', 'c2']) {
    _testOnIos('$slug opens straight to watching', (tester) async {
      await tester.pumpWidget(_app(CourseDetailScreen(slug: slug)));
      await tester.pumpAndSettle();
      expect(find.text('مشاهدة'), findsOneWidget);
      _expectNothingForSale();
    });
  }

  test('the wording iOS uses never mentions buying or the website', () {
    for (final lang in ['ar', 'en']) {
      final arb = jsonDecode(File('lib/core/i18n/app_$lang.arb').readAsStringSync()) as Map;
      for (final key in ['errNotOnAccount', 'errAccessEnded', 'noCoursesOnAccount',
          'tierOwned', 'onboard2BodyReader']) {
        final text = (arb[key] as String).toLowerCase();
        if (key == 'onboard2BodyReader') {
          // Saying some of it is free says the rest is not.
          expect(text, allOf(isNot(contains('free')), isNot(contains('مجاني'))));
        }
        for (final word in ['baytara.app', 'website', 'buy', 'paid', 'purchase', 'subscri',
            'renew', 'اشترك', 'شراء', 'مدفوع', 'تجديد', 'موقع']) {
          expect(text, isNot(contains(word)), reason: '$lang $key');
        }
      }
    }
  });

  test('no screen decides by platform on its own', () {
    // One file owns the rule, so one file can be read before a submission.
    final offenders = [
      for (final e in Directory('lib/features').listSync(recursive: true))
        if (e is File && e.path.endsWith('.dart') &&
            e.readAsStringSync().contains('TargetPlatform.iOS') &&
            !e.path.endsWith('purchase_availability.dart') &&
            !e.path.endsWith('auth_controller.dart'))
          e.path,
    ];
    expect(offenders, isEmpty);
    expect(StoreRules.isHidden('/pricing'), isFalse, reason: 'tests run as Android');
  });
}
