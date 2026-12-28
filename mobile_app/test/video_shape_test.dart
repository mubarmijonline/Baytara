import 'package:baytara/features/player/application/video_shape.dart';
import 'package:baytara/features/player/data/playback_dto.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('an upright video goes full screen upright, and stays upright', () {
    const upright = 720 / 1280;
    expect(fullscreenOrientations(upright), [DeviceOrientation.portraitUp]);
    expect(restingOrientations(upright), [DeviceOrientation.portraitUp]);
    expect(playerBoxAspect(upright), upright);
  });

  test('a wide, square or unknown video behaves as it always did', () {
    for (final aspect in [16 / 9, 1.0, null, 0.0]) {
      expect(fullscreenOrientations(aspect),
          [DeviceOrientation.landscapeLeft, DeviceOrientation.landscapeRight]);
      expect(restingOrientations(aspect), DeviceOrientation.values);
      expect(playerBoxAspect(aspect), 16 / 9);
    }
  });

  test('the shape comes with the session, and an older server leaves it unknown', () {
    final json = {'otp': 'o', 'playbackInfo': 'p', 'session_id': 's'};
    expect(PlaybackSession.fromJson({...json, 'aspect_ratio': 0.5625}).aspectRatio, 0.5625);
    expect(PlaybackSession.fromJson(json).aspectRatio, isNull);
  });
}
