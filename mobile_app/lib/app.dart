import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import 'core/design/no_bounce.dart';
import 'core/i18n/app_localizations.dart';
import 'core/i18n/locale_controller.dart';
import 'core/links/app_link.dart';
import 'core/push/push_controller.dart';
import 'core/theme/app_theme.dart';
import 'features/payments/application/deep_links.dart';
import 'router/app_router.dart';
import 'router/back_button.dart';
import 'router/guards.dart';

class BaytaraApp extends ConsumerStatefulWidget {
  const BaytaraApp({super.key});

  @override
  ConsumerState<BaytaraApp> createState() => _BaytaraAppState();
}

class _BaytaraAppState extends ConsumerState<BaytaraApp> {
  final _deepLinks = DeepLinkService();

  late final _backButton = AppBackButtonDispatcher(
    currentPath: () =>
        ref.read(routerProvider).routerDelegate.currentConfiguration.uri.path,
    goHome: () => ref.read(routerProvider).go(Routes.home),
  );

  @override
  void initState() {
    super.initState();
    // Started once for the life of the app so a shared link is caught whether the app was
    // running or cold started.
    _deepLinks.start(_onDeepLink);
    // Created here so it follows the session for the life of the app.
    ref.read(pushProvider);
  }

  void _onDeepLink(Uri uri) {
    // No payment return is handled here: checkout is website-only, so the gateway's
    // redirect to /payment/callback belongs to the browser the user paid in. The app no
    // longer claims that path (AndroidManifest.xml).

    // A shared page: a book summary or an article. The OS handed it to us because the app
    // claims those paths on baytara.app, so the reader lands on the screen rather than in
    // a browser -- and someone without the app installed gets the website, which is the
    // point of sharing the site's URL rather than a private scheme.
    final location = locationForLink(uri);
    if (location != null) {
      ref.read(routerProvider).push(location);
      return;
    }

    // Claimed but unmapped. Rather than swallowing the tap, hand it back to the browser so
    // the reader still gets the page. `externalApplication` is what stops it bouncing
    // straight back into this app.
    unawaited(launchUrl(uri, mode: LaunchMode.externalApplication));
  }

  @override
  void dispose() {
    _deepLinks.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final locale = ref.watch(localeProvider);
    final router = ref.watch(routerProvider);

    return MaterialApp.router(
      onGenerateTitle: (context) => L10n.of(context).appName,
      debugShowCheckedModeBanner: false,
      scrollBehavior: const NoBounce(),
      // Spelled out rather than passed as routerConfig, which does not accept a back button
      // dispatcher of our own alongside it.
      routeInformationProvider: router.routeInformationProvider,
      routeInformationParser: router.routeInformationParser,
      routerDelegate: router.routerDelegate,
      backButtonDispatcher: _backButton,

      // Back always comes to Flutter. By default Flutter tells Android whether it has a page
      // to pop, and inside the tab shell that answer was wrong: a tab reported nothing to
      // pop, so Android closed the app without asking (router/back_button.dart decides now).
      onNavigationNotification: (_) {
        SystemNavigator.setFrameworkHandlesBack(true);
        return true;
      },

      // Arabic first. Directionality follows the locale automatically, so switching to
      // English flips the whole tree to LTR without any per-widget handling.
      locale: locale,
      supportedLocales: supportedLocales,
      localizationsDelegates: const [
        L10n.delegate,
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],

      theme: AppTheme.forLocale(locale),
    );
  }
}
