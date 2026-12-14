// Back used to close the app from any tab, and from sign-in, because those pages have nothing
// behind them. It must reach Home first, and leave only from Home (client, 2026-12-14).
import 'package:baytara/router/back_button.dart';
import 'package:baytara/router/guards.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

void main() {
  late GoRouter router;
  late int left;

  Future<void> start(WidgetTester tester, String location) async {
    left = 0;
    Widget page(String name) => Scaffold(body: Text(name));
    router = GoRouter(initialLocation: location, routes: [
      ShellRoute(
        builder: (_, _, child) => child,
        routes: [
          GoRoute(path: Routes.home, builder: (_, _) => page('home')),
          GoRoute(path: Routes.courses, builder: (_, _) => page('courses')),
        ],
      ),
      GoRoute(path: Routes.signIn, builder: (_, _) => page('sign in')),
      GoRoute(path: Routes.phoneGate, builder: (_, _) => page('phone gate')),
      GoRoute(path: '/courses/:slug', builder: (_, _) => page('course')),
    ]);
    addTearDown(router.dispose);
    await tester.pumpWidget(MaterialApp.router(
      routeInformationProvider: router.routeInformationProvider,
      routeInformationParser: router.routeInformationParser,
      routerDelegate: router.routerDelegate,
      backButtonDispatcher: AppBackButtonDispatcher(
        currentPath: () => router.routerDelegate.currentConfiguration.uri.path,
        goHome: () => router.go(Routes.home),
        leave: () async => left++,
      ),
    ));
    await tester.pumpAndSettle();
  }

  Future<void> back(WidgetTester tester) async {
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
  }

  testWidgets('from a tab, Back goes Home and only then leaves', (tester) async {
    await start(tester, Routes.courses);
    await back(tester);
    expect(find.text('home'), findsOneWidget);
    expect(left, 0);
    await back(tester);
    expect(left, 1);
  });

  testWidgets('from sign-in with nothing behind it, Back goes Home', (tester) async {
    await start(tester, Routes.home);
    router.go(Routes.signIn);
    await tester.pumpAndSettle();
    await back(tester);
    expect(find.text('home'), findsOneWidget);
    expect(left, 0);
  });

  testWidgets('a pushed page closes onto the page under it', (tester) async {
    await start(tester, Routes.courses);
    router.push('/courses/equine');
    await tester.pumpAndSettle();
    expect(find.text('course'), findsOneWidget);
    await back(tester);
    expect(find.text('courses'), findsOneWidget);
    expect(left, 0);
  });

  testWidgets('the phone gate leaves instead of looping through Home', (tester) async {
    await start(tester, Routes.phoneGate);
    await back(tester);
    expect(left, 1);
    expect(find.text('phone gate'), findsOneWidget);
  });
}
