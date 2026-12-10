// The phone's screen, sent as X-Baytara-Device-Screen ("android 412x892").
//
// The server allows two devices per account. The app and the website on one phone cannot
// share an id, so without this they took two slots, and so did a reinstalled app (new id).
// The website reads window.screen on the same phone, which is the display size in
// logical pixels: the same figure as the display's physical size over its pixel ratio
// here. The server allows for a pixel or two of rounding between the two
// (_phone_screen in backend/app/api/v1/auth.py).
import 'package:flutter/foundation.dart';

/// The header value from a display reading, or null when there is nothing to send.
@visibleForTesting
String? deviceScreenFor({
  required bool isWeb,
  required TargetPlatform platform,
  required double physicalWidth,
  required double physicalHeight,
  required double pixelRatio,
}) {
  // On web the browser is the client, and it sends its own reading.
  if (isWeb || pixelRatio <= 0) return null;
  final String name;
  switch (platform) {
    case TargetPlatform.android:
      name = 'android';
    case TargetPlatform.iOS:
      name = 'ios';
    default:
      return null;
  }
  final w = (physicalWidth / pixelRatio).round();
  final h = (physicalHeight / pixelRatio).round();
  if (w <= 0 || h <= 0) return null;
  return '$name ${w}x$h';
}

/// This phone's reading, or null off a phone or before the engine knows the display.
String? deviceScreen() {
  final displays = PlatformDispatcher.instance.displays;
  if (displays.isEmpty) return null;
  final display = displays.first;
  return deviceScreenFor(
    isWeb: kIsWeb,
    platform: defaultTargetPlatform,
    physicalWidth: display.size.width,
    physicalHeight: display.size.height,
    pixelRatio: display.devicePixelRatio,
  );
}
