// Which way a video wants the phone held (client, 2026-12-28).
//
// Many of the lectures were filmed upright. Full screen always turned the phone sideways, so
// an upright lecture became a narrow strip in the middle and the slides in it could not be
// read. VdoCipher's own player picks the right way from the video; our full screen overrode
// it. Both now follow the shape.
import 'package:flutter/services.dart';

/// What the player assumes until the shape is known, as it always did.
const double kDefaultAspect = 16 / 9;

/// Width over height below one. A square or an unknown shape is treated as a wide video.
bool isUpright(double? aspect) => aspect != null && aspect > 0 && aspect < 1;

/// The box the picture is drawn in: the video's own shape when it is upright. Wide videos
/// keep the 16:9 box the players were laid out for.
double playerBoxAspect(double? aspect) => isUpright(aspect) ? aspect! : kDefaultAspect;

/// How the phone is held in full screen.
List<DeviceOrientation> fullscreenOrientations(double? aspect) => isUpright(aspect)
    ? const [DeviceOrientation.portraitUp]
    : const [DeviceOrientation.landscapeLeft, DeviceOrientation.landscapeRight];

/// How it may be held otherwise. An upright video stays upright: turning the phone would
/// only make it smaller.
List<DeviceOrientation> restingOrientations(double? aspect) =>
    isUpright(aspect) ? const [DeviceOrientation.portraitUp] : DeviceOrientation.values;
