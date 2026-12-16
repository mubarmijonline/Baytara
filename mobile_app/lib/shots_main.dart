// App Store screenshot entrypoint. NOT the app: `lib/main.dart` is what ships.
//
// Unlike demo_main.dart this talks to the live API, signed out, because a store listing has
// to show the real catalogue. On iOS that is the free content only (core/store/store_rules).
//
// What it changes, and nothing else: the first-run tour is marked seen, the Apple button is
// shown whether or not the server is set up for it, and the app follows the route served at
// http://localhost:8099/route, which tool/ios_screenshots.sh moves along. (A simulator
// shares the Mac's localhost; an iOS app cannot read environment variables through Dart.)
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'app.dart';
import 'core/providers.dart';
import 'features/auth/application/auth_controller.dart';
import 'router/app_router.dart';

class _SeenOnboarding extends OnboardingSeen {
  @override
  bool? build() => true;
}

const _tabs = {'/', '/courses', '/content', '/auth'};

Future<String?> _wanted(HttpClient http) async {
  try {
    final response =
        await (await http.getUrl(Uri.parse('http://localhost:8099/route'))).close();
    return (await utf8.decodeStream(response)).trim();
  } catch (_) {
    return null;
  }
}

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final container = ProviderContainer(overrides: [
    verboseNetworkLoggingProvider.overrideWithValue(false),
    onboardingSeenProvider.overrideWith(_SeenOnboarding.new),
    appleSignInEnabledProvider.overrideWith((ref) async => true),
  ]);
  runApp(UncontrolledProviderScope(container: container, child: const BaytaraApp()));

  final http = HttpClient();
  var current = '/';
  Timer.periodic(const Duration(seconds: 1), (_) async {
    final route = await _wanted(http);
    if (route == null || route.isEmpty || route == current) return;
    current = route;
    final router = container.read(routerProvider);
    if (_tabs.contains(route)) return router.go(route);
    // Over a tab, as a person would get there, so the back arrow is on the page.
    router.go('/');
    unawaited(router.push(route));
  });
}
