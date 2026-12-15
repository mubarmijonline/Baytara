// What Android's Back does when there is nothing left to pop.
//
// Every page is first offered the press, so a pushed screen, an open dialog or a sheet closes
// as usual. What is left is a page with nothing behind it, which go_router produces often:
// the tabs, and anywhere reached with `go` or by a guard redirect (sign-in among them). There
// the system default closed the app outright. Now it returns to Home, and from Home it puts
// the app in the background with its state intact.
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

import 'guards.dart';

const _window = MethodChannel('app.baytara/window');

/// Puts the app in the background. Falls back to the ordinary exit if the host cannot.
Future<void> leaveApp() async {
  try {
    if (await _window.invokeMethod<bool>('moveToBackground') ?? false) return;
  } on PlatformException {
    // Fall through.
  } on MissingPluginException {
    // Fall through.
  }
  await SystemNavigator.pop();
}

/// Pages Back leaves the app from. The phone gate is here because a guard holds the user on
/// it: sending them Home would bring them straight back, and Back would appear dead.
bool backLeavesApp(String path) => const {
      Routes.home,
      Routes.splash,
      Routes.onboarding,
      Routes.phoneGate,
    }.contains(path);

class AppBackButtonDispatcher extends RootBackButtonDispatcher {
  AppBackButtonDispatcher({
    required this.currentPath,
    required this.goHome,
    this.leave = leaveApp,
  });

  final String Function() currentPath;
  final VoidCallback goHome;
  final Future<void> Function() leave;

  @override
  Future<bool> didPopRoute() async {
    if (await super.didPopRoute()) return true;
    if (backLeavesApp(currentPath())) {
      await leave();
    } else {
      goHome();
    }
    return true;
  }
}
