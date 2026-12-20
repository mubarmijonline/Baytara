// How far into a video the viewer is, along the foot of its thumbnail. Nothing at all for a
// video they have not started.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/i18n/app_localizations.dart';
import '../../../../core/theme/tokens.dart';
import '../../../learning/application/learning_providers.dart';

class VideoProgressBar extends ConsumerWidget {
  const VideoProgressBar({super.key, required this.videoId, this.height = 4});
  final int videoId;
  final double height;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final percent = ref.watch(videoProgressProvider).value?[videoId] ?? 0;
    if (percent <= 0) return const SizedBox.shrink();
    // Left to right in Arabic too, like the player's own bar: the same moment of a video
    // has to be in the same place in both.
    return Directionality(
      textDirection: TextDirection.ltr,
      child: LinearProgressIndicator(
        value: percent / 100,
        minHeight: height,
        color: BrandColors.gold,
        // Dark enough to show the bar's full length over a white slide.
        backgroundColor: Colors.black.withValues(alpha: 0.45),
        semanticsLabel: L10n.of(context).videoWatched(percent),
      ),
    );
  }
}
