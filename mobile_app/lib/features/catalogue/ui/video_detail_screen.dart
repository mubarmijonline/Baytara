// A single video.
//
// This is where a standalone video is played from, so it carries the same access reasoning
// as the course page: the button offered is the one the server would honour, and a tier the
// user is barred from offers no purchase at all.
//
// Unlike a course-tree lesson, a /videos/<id> response DOES carry `can_play`, so that flag is
// authoritative here and AccessState defers to it.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/access/access.dart';
import '../../../core/i18n/app_localizations.dart';
import '../../../core/i18n/error_copy.dart';
import '../../../core/network/dio_client.dart';
import '../../../core/theme/branded_title.dart';
import '../../../core/design/whole_image.dart';
import '../../../core/theme/tokens.dart';
import '../../payments/data/purchase_availability.dart';
import '../../auth/domain/session.dart';
import '../application/catalogue_providers.dart';
import '../data/catalogue_dto.dart';
import 'widgets/access_badge.dart';
import 'widgets/course_card.dart';
import 'widgets/verify_prompt.dart';
import 'widgets/video_progress_bar.dart';
import '../../../core/design/brand_loader.dart';
import '../../../core/design/error_state.dart';

class VideoDetailScreen extends ConsumerWidget {
  const VideoDetailScreen({super.key, required this.videoId});
  final int videoId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final async = ref.watch(videoDetailProvider(videoId));

    return Scaffold(
      // The same bar as the other pages, rather than an empty strip above the picture.
      appBar: AppBar(title: BrandedTitle(l.videosTitle)),
      body: async.when(
        loading: () => const Center(child: BrandLoader()),
        error: (e, _) => ErrorState(
          message: asApiException(e).code.message(l),
          onRetry: () => ref.invalidate(videoDetailProvider(videoId)),
        ),
        data: (video) => _Body(video: video),
      ),
    );
  }
}

class _Body extends ConsumerWidget {
  const _Body({required this.video});
  final Video video;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final access = AccessState.resolve(
      session: ref.watch(sessionProvider),
      tier: video.tier,
      serverLockReason: video.lockReason,
      canPlay: video.canPlay,
    );
    final duration = durationLabel(video.durationMinutes ?? 0, l);

    final canPlay = access.isOpen && video.hasVideo;

    return ListView(
      padding: EdgeInsets.zero,
      children: [
        AspectRatio(
          aspectRatio: 16 / 9,
          child: DecoratedBox(
            decoration: BoxDecoration(gradient: BrandGradients.thumbFor(video.id)),
            child: Stack(
              fit: StackFit.expand,
              children: [
                if (video.poster?.isNotEmpty ?? false) WholeImage(video.poster!),
                _PlayBadge(open: canPlay),
                Align(
                  alignment: Alignment.bottomCenter,
                  child: VideoProgressBar(videoId: video.id, height: 5),
                ),
                // The whole picture plays, not only the badge: it is what people tap.
                if (canPlay)
                  Semantics(
                    button: true,
                    label: l.watchNow,
                    child: Material(
                      type: MaterialType.transparency,
                      child: InkWell(onTap: () => _play(context, video)),
                    ),
                  ),
              ],
            ),
          ),
        ),
        Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(children: [
                TierChip(tier: video.tier),
                if (duration != null) ...[
                  const SizedBox(width: 10),
                  Text(duration,
                      style: const TextStyle(
                          fontSize: 12.5, color: BrandColors.muted2)),
                ],
                if (video.isProtected) ...[
                  const SizedBox(width: 10),
                  const Icon(Icons.shield_outlined,
                      size: 14, color: BrandColors.muted2),
                ],
              ]),
              const SizedBox(height: 14),
              Text(video.title,
                  style: const TextStyle(
                      fontSize: 20, fontWeight: FontWeight.w800, height: 1.5,
                      color: BrandColors.ink)),
              if (video.instructor != null) ...[
                const SizedBox(height: 8),
                Text(video.instructor!.name,
                    style: const TextStyle(
                        fontSize: 13, color: BrandColors.muted2)),
              ],
              const SizedBox(height: 20),
              _Cta(video: video, access: access),
              if (video.description.trim().isNotEmpty) ...[
                const SizedBox(height: 26),
                Text(l.courseAbout,
                    style: const TextStyle(
                        fontSize: 16, fontWeight: FontWeight.w800,
                        color: BrandColors.ink)),
                const SizedBox(height: 10),
                Text(video.description,
                    style: const TextStyle(
                        fontSize: 14, height: 1.9, color: BrandColors.ink2)),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

/// Opens the player, which starts by itself. course_id 0 means "no course context": the
/// server resolves the video as standalone.
void _play(BuildContext context, Video video) => context.push('/learn/0/${video.id}');

/// On a dark disc, because the pictures are as often white slides as photographs, and a bare
/// white icon disappeared on them.
class _PlayBadge extends StatelessWidget {
  const _PlayBadge({required this.open});
  final bool open;

  @override
  Widget build(BuildContext context) => Center(
        child: Container(
          width: 64,
          height: 64,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: BrandColors.ink.withValues(alpha: 0.78),
            border: Border.all(color: Colors.white.withValues(alpha: 0.9), width: 2),
          ),
          child: Icon(open ? Icons.play_arrow_rounded : Icons.lock_outline,
              size: open ? 40 : 28, color: Colors.white),
        ),
      );
}

class _Cta extends StatelessWidget {
  const _Cta({required this.video, required this.access});

  final Video video;
  final AccessState access;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);

    // Nothing is on sale to someone the audience rule bars, so no button is offered.
    if (access.reason == LockReason.nonVeterinariansOnly) {
      return _Notice(text: l.lockNonVets);
    }
    // A video with no media attached cannot be played however entitled the user is.
    if (!video.hasVideo) {
      return _Notice(text: l.errNoVideo);
    }

    // Buying is website-only (see purchase_availability.dart): the price stays on the page,
    // but there is no button and, on iOS, no link out.
    if (access.reason == LockReason.needsPurchase) {
      return _Notice(text: PurchaseAvailability.unavailableNotice(l));
    }
    if (access.reason == LockReason.needsBaytarian) {
      return const VerifyToWatchPrompt();
    }

    final (label, onTap) = switch (access.reason) {
      LockReason.none => (
          l.watchNow,
          () => _play(context, video),
        ),
      LockReason.needsAccount => (l.authSignIn, () => context.push('/auth')),
      LockReason.needsPhone => (l.phoneSave, () => context.push('/auth/phone')),
      // Returned early above, with the sentence and the button the website shows.
      LockReason.needsBaytarian => (l.verifyNow, () => context.push('/verify')),
      // Returned early above, but the compiler cannot see that.
      LockReason.needsPurchase || LockReason.nonVeterinariansOnly => (l.lockNonVets, () {}),
    };

    return SizedBox(
      width: double.infinity,
      child: FilledButton(onPressed: onTap, child: Text(label)),
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice({required this.text});
  final String text;

  @override
  Widget build(BuildContext context) => Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
        decoration: BoxDecoration(
          color: BrandColors.surfaceMuted,
          border: Border.all(color: BrandColors.line),
          borderRadius: BorderRadius.circular(12),
        ),
        child: Row(children: [
          const Icon(Icons.info_outline, size: 18, color: BrandColors.muted2),
          const SizedBox(width: 10),
          Expanded(
            child: Text(text,
                style: const TextStyle(
                    fontSize: 13.5, height: 1.6, color: BrandColors.ink2)),
          ),
        ]),
      );
}
