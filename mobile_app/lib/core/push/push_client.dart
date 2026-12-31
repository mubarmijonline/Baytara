// The phone's side of OneSignal, behind an interface so the rules in push_controller.dart can
// be tested without a phone.
import 'package:flutter/foundation.dart';
import 'package:onesignal_flutter/onesignal_flutter.dart';

/// Public, like a pixel id: it says which app this is and permits nothing. The key that can
/// send lives on the server only.
const kOneSignalAppId = '84af4d9d-f689-4986-b3fc-2c5691cc58e6';

abstract interface class PushClient {
  /// Android only for now. iPhone needs Apple's push key first (docs/milestones/60).
  bool get supported;

  /// Starts the SDK. Nothing about this phone reaches OneSignal before this is called.
  Future<void> start({
    required void Function() onTap,
    required void Function() onArrive,
    required void Function(bool allowed) onPermission,
  });

  Future<void> login(String name);
  Future<void> logout();
  bool get allowed;
  Future<bool> canAsk();

  /// Android's own question. With [orSettings], opens the phone's settings when Android will
  /// not ask again because it was already refused.
  Future<bool> ask({bool orSettings = false});
}

class OneSignalClient implements PushClient {
  const OneSignalClient();

  @override
  bool get supported => defaultTargetPlatform == TargetPlatform.android;

  @override
  Future<void> start({
    required void Function() onTap,
    required void Function() onArrive,
    required void Function(bool allowed) onPermission,
  }) async {
    await OneSignal.initialize(kOneSignalAppId);
    OneSignal.Notifications.addPermissionObserver(onPermission);
    OneSignal.Notifications.addForegroundWillDisplayListener((_) => onArrive());
    OneSignal.Notifications.addClickListener((_) => onTap());
  }

  @override
  Future<void> login(String name) => OneSignal.login(name);

  @override
  Future<void> logout() => OneSignal.logout();

  @override
  bool get allowed => OneSignal.Notifications.permission;

  @override
  Future<bool> canAsk() => OneSignal.Notifications.canRequest();

  @override
  Future<bool> ask({bool orSettings = false}) =>
      OneSignal.Notifications.requestPermission(orSettings);
}
