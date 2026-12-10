import 'package:baytara/core/network/device_screen.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('a phone reports its screen in logical pixels, as its browser does', () {
    // 1080x2340 at 2.625: Chrome on this phone reports about 412x892.
    expect(
      deviceScreenFor(
        isWeb: false,
        platform: TargetPlatform.android,
        physicalWidth: 1080,
        physicalHeight: 2340,
        pixelRatio: 2.625,
      ),
      'android 411x891',
    );
    expect(
      deviceScreenFor(
        isWeb: false,
        platform: TargetPlatform.iOS,
        physicalWidth: 1179,
        physicalHeight: 2556,
        pixelRatio: 3,
      ),
      'ios 393x852',
    );
  });

  test('nothing is sent from web or a desktop', () {
    for (final (web, platform) in [
      (true, TargetPlatform.android),
      (false, TargetPlatform.windows),
      (false, TargetPlatform.macOS),
    ]) {
      expect(
        deviceScreenFor(
          isWeb: web,
          platform: platform,
          physicalWidth: 1920,
          physicalHeight: 1080,
          pixelRatio: 1,
        ),
        isNull,
      );
    }
  });
}
