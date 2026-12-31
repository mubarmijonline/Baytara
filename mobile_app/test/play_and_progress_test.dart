// The course and video pages after the owner's notes of 2026-12-17: the cover is whole, the
// picture plays, its bar shows how far in the viewer is, and neither page can be pulled
// down to show white.
import 'dart:io';

import 'package:baytara/core/access/access.dart';
import 'package:baytara/core/i18n/app_localizations.dart';
import 'package:baytara/core/design/no_bounce.dart';
import 'package:baytara/core/design/whole_image.dart';
import 'package:baytara/core/theme/branded_title.dart';
import 'package:baytara/features/auth/domain/session.dart';
import 'package:baytara/features/catalogue/application/catalogue_providers.dart';
import 'package:baytara/features/catalogue/data/catalogue_dto.dart';
import 'package:baytara/features/catalogue/ui/course_detail_screen.dart';
import 'package:baytara/features/catalogue/ui/video_detail_screen.dart';
import 'package:baytara/features/learning/application/learning_providers.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

class _SignedIn extends SessionController {
  @override
  SessionState build() =>
      const SessionSignedIn(AuthUser(id: 1, name: 'A', email: 'a@b.c', phone: '+20100'));
}

Video _video(int id, {bool canPlay = true, bool hasVideo = true}) => Video(
    id: id, title: 'Lecture $id', tier: AccessTier.free, isPaid: false,
    hasVideo: hasVideo, canPlay: canPlay, poster: 'https://x.test/p.jpg');

final _course = Course(
    id: 9, title: 'Course', slug: 'c', description: 'About', tier: AccessTier.free,
    price: 0, currency: 'EGP', isPaid: false, image: 'https://x.test/c.jpg',
    videos: [_video(1), _video(2)]);

Future<void> _open(WidgetTester tester, String at,
    {Size size = const Size(390, 844), Video? video, Map<int, int> progress = const {}}) async {
  tester.view
    ..physicalSize = size
    ..devicePixelRatio = 1
    ..padding = const FakeViewPadding(top: 47);
  addTearDown(tester.view.reset);
  final router = GoRouter(initialLocation: '/', routes: [
    GoRoute(path: '/', builder: (_, _) => const SizedBox.shrink()),
    GoRoute(path: '/c', builder: (_, _) => const CourseDetailScreen(slug: 'c')),
    GoRoute(path: '/v', builder: (_, _) => const VideoDetailScreen(videoId: 1)),
    GoRoute(
        path: '/learn/:c/:v',
        builder: (_, s) => Text('playing ${s.pathParameters['v']}')),
  ]);
  await tester.pumpWidget(ProviderScope(
    overrides: [
      sessionProvider.overrideWith(_SignedIn.new),
      courseDetailProvider('c').overrideWith((ref) async => _course),
      videoDetailProvider(1).overrideWith((ref) async => video ?? _video(1)),
      enrollmentsProvider.overrideWith((ref) async => const []),
      videoProgressProvider.overrideWith((ref) async => progress),
    ],
    child: MaterialApp.router(
      routerConfig: router,
      scrollBehavior: const NoBounce(), // as in app.dart
      theme: ThemeData(platform: TargetPlatform.iOS), // where pages bounce
      locale: const Locale('en'),
      localizationsDelegates: L10n.localizationsDelegates,
      supportedLocales: L10n.supportedLocales,
    ),
  ));
  router.push(at);
  await tester.pumpAndSettle();
}

List<double?> _bars(WidgetTester tester) => tester
    .widgetList<LinearProgressIndicator>(find.byType(LinearProgressIndicator))
    .map((b) => b.value)
    .toList();

void main() {
  testWidgets('a cover fills the width at its own shape, below the clock', (tester) async {
    await _open(tester, '/c');
    final cover = tester.getRect(find.byType(WholeImage).first);
    expect(cover.left, 0);
    expect(cover.width, 390);
    expect(cover.top, 47, reason: 'under the clock, the title in the artwork was covered');
    expect(cover.width / cover.height, closeTo(16 / 9, 0.01), reason: 'nothing to crop');
  });

  testWidgets('a cover leaves room for the page on a tablet on its side', (tester) async {
    await _open(tester, '/c', size: const Size(1376, 1032));
    expect(tester.getRect(find.byType(WholeImage).first).height, closeTo(1032 * 0.45, 1));
  });

  testWidgets('the picture plays, and so does the button', (tester) async {
    for (final target in [find.byType(WholeImage), find.text('Watch now')]) {
      await _open(tester, '/v');
      await tester.tap(target, warnIfMissed: false);
      await tester.pumpAndSettle();
      expect(find.text('playing 1'), findsOneWidget);
    }
  });

  testWidgets('a picture with nothing behind it does not pretend to play', (tester) async {
    await _open(tester, '/v', video: _video(1, hasVideo: false));
    expect(find.byIcon(Icons.lock_outline), findsOneWidget);
    await tester.tap(find.byType(WholeImage), warnIfMissed: false);
    await tester.pumpAndSettle();
    expect(find.textContaining('playing'), findsNothing);
  });

  testWidgets('how far in shows on the video page', (tester) async {
    final semantics = tester.ensureSemantics();
    await _open(tester, '/v', progress: {1: 40});
    expect(_bars(tester), [0.4]);
    expect(find.bySemanticsLabel(RegExp('40% watched')), findsOneWidget);
    semantics.dispose();
  });

  testWidgets('and on each card of the course, only where it was started', (tester) async {
    await _open(tester, '/c', size: const Size(390, 2000), progress: {2: 75});
    expect(find.text('Lecture 1'), findsOneWidget);
    expect(_bars(tester), [0.75]);
  });

  testWidgets('the video page has the brand bar, not an empty strip', (tester) async {
    await _open(tester, '/v');
    expect(find.byType(BrandedTitle), findsOneWidget);
  });

  for (final page in ['/c', '/v']) {
    testWidgets('$page cannot be pulled down to show white', (tester) async {
      await _open(tester, page);
      final before = tester.getRect(find.byType(WholeImage).first);
      final drag = await tester.startGesture(const Offset(200, 500));
      for (var i = 0; i < 10; i++) {
        await drag.moveBy(const Offset(0, 30));
        await tester.pump(const Duration(milliseconds: 16));
      }
      expect(tester.getRect(find.byType(WholeImage).first), before);
      await drag.up();
      await tester.pumpAndSettle();
    });
  }

  test('a near match fills the space, a different shape is framed', () {
    const wide = 16 / 9;
    expect(WholeImage.fits(1376 / 768, wide), isTrue); // the live covers
    expect(WholeImage.fits(2720 / 1530, wide), isTrue);
    expect(WholeImage.fits(9 / 16, wide), isFalse); // an upright poster, live today
    expect(WholeImage.fits(3 / 4, wide), isFalse); // an article cover, live today
    expect(WholeImage.fits(16 / 10, wide), isFalse);
  });

  test('no screen goes back to the old ways', () {
    final problems = <String>[];
    for (final file in Directory('lib').listSync(recursive: true).whereType<File>()) {
      if (!file.path.endsWith('.dart') || file.path.contains('lib/demo')) continue;
      final source = file.readAsStringSync();
      void flag(String what, bool wrong) => wrong ? problems.add('${file.path}: $what') : null;
      flag('an app bar with nothing in it', source.contains('AppBar()'));
      flag(
          'a network picture cropped to fill; use WholeImage',
          !file.path.endsWith('whole_image.dart') &&
              !file.path.endsWith('book_detail_screen.dart') && // fixed width, free height
              // A 9:16 picture in a 9:16 card; the wide one behind it loses only its side bars.
              !file.path.endsWith('reel_strip.dart') &&
              RegExp(r'Image\.network\([^;]*BoxFit\.cover').hasMatch(source));
      flag('a page that bounces',
          !file.path.contains('onboarding') && source.contains('BouncingScrollPhysics'));
    }
    expect(problems, isEmpty);
    expect(File('lib/app.dart').readAsStringSync(), contains('scrollBehavior: const NoBounce()'));
  });
}
