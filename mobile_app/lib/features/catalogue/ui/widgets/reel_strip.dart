// The platform's own clips as what they are: upright reels, side by side, scrolled sideways.
//
// As ordinary wide cards they looked like the free lectures further down, so the home page
// seemed to show one section twice (client, 2026-12-31). The website's half of this is
// frontend/web/src/components/ReelStrip.jsx.
import 'package:flutter/material.dart';

import '../../../../core/i18n/app_localizations.dart';
import '../../../../core/theme/tokens.dart';
import '../../data/catalogue_dto.dart';
import 'course_card.dart' show durationLabel;

class ReelStrip extends StatelessWidget {
  const ReelStrip({super.key, required this.videos, required this.onOpen});

  final List<Video> videos;
  final void Function(Video video) onOpen;

  static const _edge = 20.0;
  static const _gap = 12.0;

  /// Two cards and a third of the next one, so the cut card says there is more. The upper
  /// limit keeps a tablet from showing two enormous ones.
  static double cardWidth(double available) =>
      ((available - _edge - 2 * _gap) / 2.3).clamp(110.0, 206.0);

  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, box) {
        final width = cardWidth(box.maxWidth);
        return SizedBox(
          height: width * 16 / 9,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: _edge),
            itemCount: videos.length,
            separatorBuilder: (_, _) => const SizedBox(width: _gap),
            itemBuilder: (context, i) => SizedBox(
              width: width,
              child: ReelCard(video: videos[i], onTap: () => onOpen(videos[i])),
            ),
          ),
        );
      });
}

class ReelCard extends StatelessWidget {
  const ReelCard({super.key, required this.video, required this.onTap});

  final Video video;
  final VoidCallback onTap;

  /// The upright picture; failing that the wide one, whose middle is the clip itself;
  /// failing both, nothing, and the brand background behind shows.
  static Widget _picture(List<String> urls) => urls.isEmpty
      ? const SizedBox.shrink()
      : Image.network(
          urls.first,
          fit: BoxFit.cover,
          errorBuilder: (_, _, _) => _picture(urls.sublist(1)),
        );

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final duration = durationLabel(video.durationMinutes ?? 0, l);
    final pictures = [
      for (final url in [video.posterTall, video.poster])
        if (url != null && url.isNotEmpty) url,
    ];

    return Semantics(
      container: true,
      button: true,
      label: [l.openVideoNamed(video.title), ?duration].join(', '),
      onTap: onTap,
      excludeSemantics: true,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(16),
        child: Stack(
          fit: StackFit.expand,
          children: [
            DecoratedBox(
                decoration: BoxDecoration(gradient: BrandGradients.thumbFor(video.id))),
            _picture(pictures),
            // Dark enough under the title to read it over any picture.
            DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [
                    BrandColors.utilityBar.withValues(alpha: 0),
                    BrandColors.utilityBar.withValues(alpha: 0.92),
                  ],
                  stops: const [0.42, 1],
                ),
              ),
            ),
            if (duration != null)
              PositionedDirectional(
                top: 8,
                start: 8,
                end: 8,
                child: Align(
                  alignment: AlignmentDirectional.topStart,
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                    decoration: BoxDecoration(
                      color: BrandColors.utilityBar.withValues(alpha: 0.82),
                      borderRadius: BorderRadius.circular(6),
                    ),
                    child: Text(duration,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.w700,
                            color: Colors.white)),
                  ),
                ),
              ),
            // A little above the middle, clear of a two-line title in large text.
            Align(
              alignment: const Alignment(0, -0.2),
              child: Container(
                width: 42,
                height: 42,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: BrandColors.utilityBar.withValues(alpha: 0.72),
                  border: Border.all(
                      color: Colors.white.withValues(alpha: 0.75), width: 1.5),
                ),
                child: const Icon(Icons.play_arrow_rounded, size: 24, color: Colors.white),
              ),
            ),
            PositionedDirectional(
              start: 10,
              end: 10,
              bottom: 10,
              child: Text(
                video.title,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                    fontSize: 13,
                    height: 1.5,
                    fontWeight: FontWeight.w700,
                    color: Colors.white),
              ),
            ),
            // On top, so the ripple shows over the picture.
            Material(
              type: MaterialType.transparency,
              child: InkWell(onTap: onTap),
            ),
          ],
        ),
      ),
    );
  }
}
