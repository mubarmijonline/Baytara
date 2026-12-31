// Milestone 63: the home page's two free video sections are two different things.
//
// The platform's clips are a strip of upright reels; the free lectures are wide cards that
// name their course. They come from separate requests, so neither can repeat the other.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:baytara/core/i18n/app_localizations.dart';
import 'package:baytara/core/network/dio_client.dart';
import 'package:baytara/core/storage/device_id.dart';
import 'package:baytara/core/storage/secure_store.dart';
import 'package:baytara/core/store/store_rules.dart';
import 'package:baytara/features/auth/domain/session.dart';
import 'package:baytara/features/catalogue/application/catalogue_providers.dart';
import 'package:baytara/features/catalogue/data/catalogue_dto.dart';
import 'package:baytara/features/catalogue/data/catalogue_repository.dart';
import 'package:baytara/features/catalogue/ui/home_screen.dart';
import 'package:baytara/features/catalogue/ui/widgets/course_card.dart';
import 'package:baytara/features/catalogue/ui/widgets/reel_strip.dart';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

class _FakeStorage extends FlutterSecureStorage {
  _FakeStorage() : super();

  @override
  Future<String?> read({required String key, dynamic iOptions, dynamic aOptions,
      dynamic lOptions, dynamic wOptions, dynamic mOptions, dynamic webOptions}) async =>
      null;

  @override
  Future<void> write({required String key, required String? value, dynamic iOptions,
      dynamic aOptions, dynamic lOptions, dynamic wOptions, dynamic mOptions,
      dynamic webOptions}) async {}
}

const _longTitle = 'التشخيص بالموجات فوق الصوتية في الأبقار والجاموس خطوة بخطوة';

Map<String, dynamic> _video(int id, String title, {Map<String, dynamic> extra = const {}}) => {
      'id': id, 'title': title, 'access_type': 'free', 'has_video': true,
      'can_play': true, 'duration_minutes': 83, ...extra,
    };

class _Api implements HttpClientAdapter {
  _Api({required this.clips, required this.lectures});
  final List<Map<String, dynamic>> clips;
  final List<Map<String, dynamic>> lectures;
  final List<RequestOptions> asked = [];

  Iterable<Map<String, dynamic>> get videoRequests =>
      asked.where((r) => r.path == '/videos').map((r) => {...r.queryParameters}..remove('lang'));

  static Map<String, dynamic> _page(List<Map<String, dynamic>> v) =>
      {'videos': v, 'total': v.length, 'page': 1, 'pages': 1};

  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<List<int>>? requestStream,
      Future<void>? cancelFuture) async {
    asked.add(options);
    final q = options.queryParameters;
    final body = switch (options.path) {
      '/videos' when q['uncategorized'] == 1 => _page(clips),
      '/videos' when q['categorized'] == 1 => _page(lectures),
      '/videos' when q['access_type'] == 'vet_free' => _page([]),
      // The library's own list: both kinds together, as the real server sends it.
      '/videos' => _page([...clips, ...lectures]),
      '/courses' => {'courses': [], 'total': 0, 'page': 1, 'pages': 1},
      '/categories' => {'categories': []},
      '/instructors' => {'instructors': []},
      _ => <String, dynamic>{},
    };
    return ResponseBody.fromString(jsonEncode(body), 200,
        headers: {Headers.contentTypeHeader: [Headers.jsonContentType]});
  }

  @override
  void close({bool force = false}) {}
}

class _SignedOut extends SessionController {
  @override
  SessionState build() => const SessionSignedOut();
}

CatalogueRepository _repo(_Api api) {
  final store = SecureStore(storage: _FakeStorage());
  final client = ApiClient(
    store: store,
    deviceId: DeviceIdProvider(store),
    currentLanguage: () => 'ar',
    onSignOut: (_) {},
    baseUrl: 'https://example.test/api/v1',
  );
  client.raw.httpClientAdapter = api;
  return CatalogueRepository(client: client);
}

Widget _localized(Widget child, {String lang = 'ar', double scale = 1}) => MaterialApp(
      locale: Locale(lang),
      localizationsDelegates: L10n.localizationsDelegates,
      supportedLocales: L10n.supportedLocales,
      builder: (context, page) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(scale)),
        child: page!,
      ),
      home: child,
    );

Future<void> _home(WidgetTester tester, _Api api) async {
  tester.view.physicalSize = const Size(390, 3000);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final router = GoRouter(routes: [
    GoRoute(path: '/', builder: (_, _) => const HomeScreen()),
    GoRoute(
        path: '/videos/:id',
        builder: (_, s) => Scaffold(body: Text('video ${s.pathParameters['id']}'))),
  ]);
  await tester.pumpWidget(ProviderScope(
    overrides: [
      catalogueRepositoryProvider.overrideWithValue(_repo(api)),
      sessionProvider.overrideWith(_SignedOut.new),
    ],
    child: MaterialApp.router(
      locale: const Locale('ar'),
      localizationsDelegates: L10n.localizationsDelegates,
      supportedLocales: L10n.supportedLocales,
      routerConfig: router,
    ),
  ));
  await tester.pumpAndSettle();
}

/// Serves a one-pixel picture for the addresses in [good] and 404 for the rest.
class _Pictures extends HttpOverrides {
  _Pictures(this.good);
  final Set<String> good;
  final List<String> asked = [];

  @override
  HttpClient createHttpClient(SecurityContext? context) => _Client(this);
}

class _Client implements HttpClient {
  _Client(this.pictures);
  final _Pictures pictures;

  @override
  bool autoUncompress = true;

  @override
  Future<HttpClientRequest> getUrl(Uri url) async {
    pictures.asked.add('$url');
    return _Request(pictures.good.contains('$url'));
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => null;
}

class _Request implements HttpClientRequest {
  _Request(this.found);
  final bool found;

  @override
  Future<HttpClientResponse> close() async => _Response(found);

  @override
  dynamic noSuchMethod(Invocation invocation) => null;
}

final _pixel = base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==');

class _Response extends Stream<List<int>> implements HttpClientResponse {
  _Response(this.found);
  final bool found;

  @override
  int get statusCode => found ? 200 : 404;
  @override
  int get contentLength => found ? _pixel.length : 0;
  @override
  HttpClientResponseCompressionState get compressionState =>
      HttpClientResponseCompressionState.notCompressed;

  @override
  StreamSubscription<List<int>> listen(void Function(List<int> event)? onData,
          {Function? onError, void Function()? onDone, bool? cancelOnError}) =>
      Stream<List<int>>.fromIterable([if (found) Uint8List.fromList(_pixel)]).listen(
          onData, onError: onError, onDone: onDone, cancelOnError: cancelOnError);

  @override
  dynamic noSuchMethod(Invocation invocation) => null;
}

/// Shows one reel and gives its pictures time to load or fail.
Future<_Pictures> _reel(WidgetTester tester, Video video, Set<String> good) async {
  final pictures = _Pictures(good);
  imageCache
    ..clear()
    ..clearLiveImages();
  final client = _Client(pictures);
  debugNetworkImageHttpClientProvider = () => client;
  try {
    await tester.pumpWidget(_localized(Scaffold(
      body: Center(
          child: SizedBox(
              width: 140, height: 249, child: ReelCard(video: video, onTap: () {}))),
    )));
    for (var i = 0; i < 6; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
      await tester.pump();
    }
  } finally {
    debugNetworkImageHttpClientProvider = null;
  }
  return pictures;
}

/// The address of every picture that is really on screen.
List<String> _drawn(WidgetTester tester) => [
      for (final e in find.byType(RawImage).evaluate())
        if ((e.widget as RawImage).image != null)
          (e.findAncestorWidgetOfExactType<Image>()!.image as NetworkImage).url,
    ];

void main() {
  tearDown(() => debugDefaultTargetPlatformOverride = null);

  group('requests', () {
    test('the free lectures are asked for apart from the clips', () async {
      final api = _Api(clips: [_video(1, 'a')], lectures: [_video(2, 'b')]);
      final repo = _repo(api);
      expect((await repo.platformVideos()).single.id, 1);
      expect((await repo.freeVideos()).single.id, 2);

      final [clips, lectures] = api.videoRequests.toList();
      expect(clips, {'uncategorized': 1, 'per_page': 8});
      expect(lectures, {'access_type': 'free', 'categorized': 1, 'per_page': 4});
    });

    test('on iPhone both say so to the server, and drop anything for sale', () async {
      debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
      expect(StoreRules.readerMode, isTrue);
      final sold = _video(9, 'sold', extra: {'is_paid': true, 'can_play': false});
      final api = _Api(clips: [_video(1, 'a'), sold], lectures: [_video(2, 'b'), sold]);
      final repo = _repo(api);
      expect((await repo.platformVideos()).map((v) => v.id), [1]);
      expect((await repo.freeVideos()).map((v) => v.id), [2]);
      expect(api.videoRequests.every((q) => q['reader'] == 1), isTrue);
    });
  });

  group('the video', () {
    test('reads the upright picture and the course name', () {
      final v = Video.fromJson(_video(1, 'a', extra: {
        'poster': 'https://example.test/wide.jpg',
        'poster_tall': 'https://example.test/tall.jpg',
        'course_title': 'أساسيات السونار',
      }));
      expect(v.posterTall, 'https://example.test/tall.jpg');
      expect(v.courseTitle, 'أساسيات السونار');
    });

    test('does without them, missing or null', () {
      for (final extra in [
        <String, dynamic>{},
        <String, dynamic>{'poster_tall': null, 'course_title': null},
      ]) {
        final v = Video.fromJson(_video(1, 'a', extra: extra));
        expect(v.posterTall, isNull);
        expect(v.courseTitle, isNull);
      }
    });
  });

  group('home', () {
    testWidgets('clips are reels, lectures are cards, and neither repeats the other',
        (tester) async {
      final api = _Api(
        clips: [_video(1, 'مقطع أول'), _video(2, 'مقطع ثان')],
        lectures: [
          _video(11, 'محاضرة أولى', extra: {'course_title': 'دورة السونار'}),
          _video(12, 'محاضرة بلا دورة'),
        ],
      );
      await _home(tester, api);

      expect(find.text('تعرّف على المنصة'), findsOneWidget);
      expect(find.text('فيديوهات مجانية للجميع'), findsOneWidget);
      expect(find.byType(ReelCard), findsNWidgets(2));
      expect(find.byType(VideoCard), findsNWidgets(2));
      for (final title in ['مقطع أول', 'مقطع ثان', 'محاضرة أولى', 'محاضرة بلا دورة']) {
        expect(find.text(title), findsOneWidget);
      }
      expect(find.descendant(of: find.byType(ReelStrip), matching: find.text('مقطع أول')),
          findsOneWidget);
      // The course sits under the lecture's title.
      expect(tester.getTopLeft(find.text('دورة السونار')).dy,
          greaterThan(tester.getTopLeft(find.text('محاضرة أولى')).dy));
      expect(tester.takeException(), isNull);
    });

    testWidgets('a section with nothing in it is not there', (tester) async {
      await _home(tester, _Api(clips: [], lectures: [_video(11, 'محاضرة')]));
      expect(find.text('تعرّف على المنصة'), findsNothing);
      expect(find.byType(ReelStrip), findsNothing);
      expect(find.text('فيديوهات مجانية للجميع'), findsOneWidget);
    });

    testWidgets('and the other way round', (tester) async {
      await _home(tester, _Api(clips: [_video(1, 'مقطع')], lectures: []));
      expect(find.text('تعرّف على المنصة'), findsOneWidget);
      expect(find.text('فيديوهات مجانية للجميع'), findsNothing);
    });

    testWidgets('a tap on a reel opens that video', (tester) async {
      await _home(tester, _Api(clips: [_video(1, 'مقطع'), _video(2, 'آخر')], lectures: []));
      await tester.tap(find.byType(ReelCard).last);
      await tester.pumpAndSettle();
      expect(find.text('video 2'), findsOneWidget);
    });

    testWidgets('pull to refresh asks for both sections again', (tester) async {
      final api = _Api(clips: [_video(1, 'مقطع')], lectures: [_video(11, 'محاضرة')]);
      await _home(tester, api);
      api.asked.clear();
      final refresh = tester.widget<RefreshIndicator>(find.byType(RefreshIndicator));
      await tester.runAsync(refresh.onRefresh);
      await tester.pumpAndSettle();
      expect(api.videoRequests.where((q) => q['uncategorized'] == 1), hasLength(1));
      expect(api.videoRequests.where((q) => q['categorized'] == 1), hasLength(1));
    });
  });

  group('a reel', () {
    const wide = 'https://example.test/wide.jpg', tall = 'https://example.test/tall.jpg';
    Video video({String? poster = wide, String? posterTall = tall}) => Video(
        id: 7, title: 'مقطع', tier: Video.fromJson(_video(1, '')).tier, isPaid: false,
        poster: poster, posterTall: posterTall, durationMinutes: 2);

    testWidgets('shows the upright picture, filling the card', (tester) async {
      final asked = await _reel(tester, video(), {wide, tall});
      expect(_drawn(tester), [tall]);
      expect(asked.asked, [tall]);
      expect(tester.widget<Image>(find.byType(Image)).fit, BoxFit.cover);
    });

    testWidgets('falls back to the wide picture', (tester) async {
      final asked = await _reel(tester, video(), {wide});
      expect(asked.asked, [tall, wide]);
      expect(_drawn(tester), [wide]);
      expect(tester.takeException(), isNull);
    });

    testWidgets('uses the wide picture when the server has no upright one', (tester) async {
      await _reel(tester, video(posterTall: null), {wide});
      expect(_drawn(tester), [wide]);
    });

    testWidgets('keeps the brand background when both fail, or there is none',
        (tester) async {
      for (final v in [video(), video(poster: null, posterTall: null)]) {
        await _reel(tester, v, {});
        expect(_drawn(tester), isEmpty);
        expect(find.text('مقطع'), findsOneWidget);
        expect(tester.takeException(), isNull);
      }
    });

    testWidgets('is one labelled button, big enough to hit', (tester) async {
      final semantics = tester.ensureSemantics();
      await _reel(tester, video(), {tall});
      expect(
          tester.getSemantics(find.byType(ReelCard)),
          matchesSemantics(
              label: 'فتح الفيديو: مقطع, 2 د', isButton: true, hasTapAction: true));
      await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
      semantics.dispose();
    });
  });

  test('a phone shows two reels and part of a third', () {
    for (final screen in [320.0, 360.0, 390.0, 430.0]) {
      final card = ReelStrip.cardWidth(screen);
      final shown = (screen - 20 - 2 * 12) / card;
      expect(shown, closeTo(2.3, 0.15), reason: '$screen');
    }
  });

  for (final lang in ['ar', 'en']) {
    for (final scale in [1.0, 1.6, 2.0]) {
      for (final width in [320.0, 390.0]) {
        testWidgets('nothing overflows: $lang, text x$scale, ${width.toInt()} wide',
            (tester) async {
          tester.view.physicalSize = Size(width, 2400);
          tester.view.devicePixelRatio = 1;
          addTearDown(tester.view.reset);
          final videos = [
            for (var i = 1; i <= 4; i++)
              Video.fromJson(_video(i, '$_longTitle $i',
                  extra: {'course_title': 'دورة $_longTitle'})),
          ];
          await tester.pumpWidget(ProviderScope(
            overrides: [sessionProvider.overrideWith(_SignedOut.new)],
            child: _localized(
              lang: lang,
              scale: scale,
              Scaffold(
                body: ListView(children: [
                  ReelStrip(videos: videos, onOpen: (_) {}),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 20),
                    child: Column(children: [
                      for (final v in videos) VideoCard(video: v, showCourse: true),
                    ]),
                  ),
                ]),
              ),
            ),
          ));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          // Inside the card nothing sits on anything else either.
          final card = find.byType(ReelCard).first;
          final title = tester.getRect(
              find.descendant(of: card, matching: find.text('$_longTitle 1')));
          final play = tester.getRect(find.descendant(
              of: card, matching: find.byIcon(Icons.play_arrow_rounded)));
          expect(tester.getRect(card).contains(title.topLeft), isTrue);
          expect(play.overlaps(title), isFalse);
        });
      }
    }
  }
}
