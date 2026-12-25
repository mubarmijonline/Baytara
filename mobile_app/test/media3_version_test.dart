// VdoCipher's Android SDK refuses to load any video when the app carries a different Media3
// major.minor from the one it was built with. Nothing on the Dart side can see that, so this
// holds the two numbers together: raising vdocipher_flutter means checking which Media3 the
// new SDK expects and changing android/build.gradle.kts with it.
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

void main() {
  test('Media3 is held at the version this VdoCipher plugin expects', () {
    const expected = {'2.8.5': '1.8'};

    final plugin = RegExp(r'^  vdocipher_flutter: (\S+)$', multiLine: true)
        .firstMatch(File('pubspec.yaml').readAsStringSync())!
        .group(1);
    expect(expected, contains(plugin),
        reason: 'look up the Media3 version for vdocipher_flutter $plugin');

    final gradle = File('android/build.gradle.kts').readAsStringSync();
    expect(gradle, contains('requested.group == "androidx.media3"'));
    final media3 = RegExp(r'useVersion\("(\d+\.\d+)\.\d+"\)').firstMatch(gradle)!.group(1);
    expect(media3, expected[plugin]);
  });
}
