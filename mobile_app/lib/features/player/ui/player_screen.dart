// The lesson player.
//
// The order of operations here is the security contract, not a style choice:
//   1. turn the capture protections on BEFORE an OTP exists, so there is no window where a
//      frame could be captured unprotected;
//   2. mint, which is the only place access is granted;
//   3. play, reporting events throughout;
//   4. turn the protections off only on the way out.
//
// Every refusal from the mint is mapped to the thing the user can actually do about it,
// which is what PlaybackRecovery is for.
//
// Which player draws the picture is the server's call, not this screen's: a lesson is either
// VdoCipher-hosted or self-hosted (`Lesson.source`), and POST /video/playback answers with
// the half of the contract that path needs. Both feed the same PlaybackTelemetryBridge, so
// the heartbeat, the coverage rules and the capture guard behave identically either way.
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:vdocipher_flutter/vdocipher_flutter.dart';

import '../../../core/store/store_rules.dart';
import '../../../core/i18n/app_localizations.dart';
import '../../../core/i18n/error_copy.dart';
import '../../../core/network/api_error.dart';
import '../../../core/providers.dart';
import '../../../core/theme/tokens.dart';
import '../../learning/application/learning_providers.dart';
import '../../payments/data/purchase_availability.dart';
import '../application/playback_guard.dart';
import '../application/playback_session_controller.dart';
import '../application/telemetry_bridge.dart';
import '../application/video_shape.dart';
import '../data/playback_dto.dart';
import '../data/playback_repository.dart';
import 'local_player_view.dart';
import '../../../core/design/brand_loader.dart';

final playbackRepositoryProvider = Provider<PlaybackRepository>(
  (ref) => PlaybackRepository(client: ref.watch(apiClientProvider)),
);

class PlayerScreen extends ConsumerStatefulWidget {
  const PlayerScreen({super.key, required this.lessonId, this.courseId});

  final int lessonId;
  final int? courseId;

  @override
  ConsumerState<PlayerScreen> createState() => _PlayerScreenState();
}

class _PlayerScreenState extends ConsumerState<PlayerScreen> {
  final _guard = PlaybackGuard();

  /// Kept for dispose(), where `ref` can no longer be used.
  late final ProviderContainer _container =
      ProviderScope.containerOf(context, listen: false);

  PlaybackSessionController? _controller;
  PlaybackTelemetryBridge? _telemetry;
  VdoPlayerController? _player;

  /// Full screen asked for with a button. Turning the phone sideways is full screen too,
  /// without asking (client, 2026-12-15).
  bool _fullscreenRequested = false;
  bool? _systemUiFullscreen;

  /// Width over height of the video, once known (video_shape.dart).
  double? _aspect;
  Timer? _orientationRelease;

  bool _loading = true;

  /// The video reached its end. The server closes the session on `ended`, so whatever the
  /// viewer does next (play again, skip back) is refused as session_closed. That is a
  /// finished lesson, not an error, and it was shown as one (client, 2026-12-16).
  bool _sawEnd = false;
  bool _finished = false;
  Timer? _finishTimer;
  ApiErrorCode? _refusal;

  /// True while a capture is running. Playback stays down and the surface stays covered
  /// until the user explicitly restarts it: the condition clearing is not consent.
  bool _blockedByCapture = false;

  /// Where the server says this viewer stopped. The tracker was already told about it; the
  /// player was not, so a resumed lesson still opened at zero.
  int _resumeSeconds = 0;

  /// The VdoPlayer widget is rebuilt by every setState on this screen, and a second
  /// listener on the same controller would double every event the server counts.
  bool _vdoListenerAttached = false;


  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _container; // resolved while there is a context to resolve it from
  }

  @override
  void initState() {
    super.initState();
    _guard
      ..onCaptureChanged = _onCaptureChanged
      ..onSuspicious = _onSuspicious;
    _start();
  }

  Future<void> _start() async {
    // Protections first. Minting before this would leave a window, however short, in which
    // a frame could reach a recorder unprotected.
    await _guard.enable();

    try {
      final session = await ref
          .read(playbackRepositoryProvider)
          .mint(lessonId: widget.lessonId, courseId: widget.courseId);

      final controller = PlaybackSessionController(
        repository: ref.read(playbackRepositoryProvider),
        session: session,
        onSessionClosed: _onSessionClosed,
        onFatal: (code) => setState(() => _refusal = code),
      );
      if (session.resumePositionSeconds > 0) {
        controller.onSeek(session.resumePositionSeconds);
        _resumeSeconds = session.resumePositionSeconds;
      }

      if (!mounted) return;
      setState(() {
        _controller = controller;
        _telemetry = PlaybackTelemetryBridge(controller);
        _loading = false;
      });
      _onShape(session.aspectRatio);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _refusal = e.code;
        _loading = false;
      });
    }
  }

  void _onCaptureChanged(CaptureSignal signal) {
    if (!mounted) return;
    if (signal.captured) {
      _player?.pause();
      setState(() => _blockedByCapture = true);
      _telemetry?.onBlocked(signal.reason);
    } else {
      // The recording stopped, but playback does not resume on its own.
      setState(() => _blockedByCapture = false);
    }
  }

  void _onSuspicious(SuspiciousReason reason) {
    // Already happened and unpreventable, an iOS screenshot. Nothing to pause.
    _controller?.reportSuspicious(reason);
  }

  /// Every snapshot from either player passes here first.
  void _onSnapshot(PlaybackTelemetryBridge telemetry, PlayerSnapshot s) {
    telemetry.onSnapshot(s);
    if (s.isEnded && !_sawEnd) {
      _sawEnd = true;
      // A moment for the `ended` event to leave, then the finished panel.
      _finishTimer?.cancel();
      _finishTimer = Timer(const Duration(milliseconds: 700), _finish);
    }
  }

  void _finish() {
    if (!mounted || _finished) return;
    _orientationRelease?.cancel();
    if (_fullscreenRequested) _toggleFullscreen(true);
    setState(() {
      _controller?.dispose();
      _controller = null;
      _telemetry = null;
      _player = null;
      _vdoListenerAttached = false;
      _finished = true;
    });
  }

  /// A new session from the start: the server answers 0 for the resume point once the
  /// last session ended.
  void _watchAgain() {
    setState(() {
      _finished = false;
      _sawEnd = false;
      _refusal = null;
      _resumeSeconds = 0;
      _loading = true;
    });
    _start();
  }

  void _onSessionClosed() {
    if (!mounted) return;
    if (_sawEnd) {
      _finish();
      return;
    }
    // The session is finished server-side. Re-minting is the only way forward, and it is
    // the user's call because every mint counts against their hourly ceiling.
    setState(() {
      _controller?.dispose();
      _controller = null;
      _telemetry = null;
      _refusal = ApiErrorCode.sessionClosed;
    });
  }

  @override
  void dispose() {
    // Bank the run before tearing the session down: leaving mid-lesson without a pause lets
    // the server's sweep close the session as abandoned and loses the coverage.
    _telemetry?.onLeave();
    _controller?.dispose();
    _guard.disable();
    // The bars on the thumbnails behind this screen are out of date now. A moment later,
    // so the last position has reached the server first.
    final container = _container;
    Timer(const Duration(milliseconds: 900), () {
      try {
        container
          ..invalidate(videoProgressProvider)
          // A finished lecture moves the course on, and may have opened its exam.
          ..invalidate(enrollmentsProvider);
      } on StateError {
        // The app itself closed in the meantime.
      }
    });
    _orientationRelease?.cancel();
    _finishTimer?.cancel();
    SystemChrome.setPreferredOrientations(DeviceOrientation.values);
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
    super.dispose();
  }

  /// The shape is known: an upright video holds the phone upright from here on.
  void _onShape(double? aspect) {
    if (!mounted || aspect == null || aspect == _aspect) return;
    setState(() => _aspect = aspect);
    if (isUpright(aspect)) SystemChrome.setPreferredOrientations(restingOrientations(aspect));
  }

  /// The button: full screen the way the video was filmed, or back. After leaving, the phone
  /// is held upright for a moment and then free again, so turning it still works.
  void _toggleFullscreen(bool fullscreen) {
    _orientationRelease?.cancel();
    if (fullscreen) {
      setState(() => _fullscreenRequested = false);
      SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
      _orientationRelease = Timer(const Duration(seconds: 3), () {
        if (mounted && !_fullscreenRequested) {
          SystemChrome.setPreferredOrientations(restingOrientations(_aspect));
        }
      });
    } else {
      setState(() => _fullscreenRequested = true);
      SystemChrome.setPreferredOrientations(fullscreenOrientations(_aspect));
    }
  }

  void _applySystemUi(bool fullscreen) {
    if (_systemUiFullscreen == fullscreen) return;
    _systemUiFullscreen = fullscreen;
    SystemChrome.setEnabledSystemUIMode(
      fullscreen ? SystemUiMode.immersiveSticky : SystemUiMode.edgeToEdge,
    );
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final playing = !_loading && _refusal == null;
    final landscape =
        MediaQuery.orientationOf(context) == Orientation.landscape;
    // Turning the phone is full screen for a wide video only.
    final fullscreen =
        playing && (_fullscreenRequested || (landscape && !isUpright(_aspect)));
    _applySystemUi(fullscreen);

    return PopScope(
      // Back leaves full screen first, the lesson second.
      canPop: !_fullscreenRequested,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && _fullscreenRequested) _toggleFullscreen(true);
      },
      child: Scaffold(
        backgroundColor: fullscreen ? Colors.black : const Color(0xFF0D1430),
        appBar: fullscreen
            ? null
            : AppBar(
                backgroundColor: const Color(0xFF0D1430),
                foregroundColor: Colors.white,
                centerTitle: true,
                title: Image.asset('assets/brand/wordmark_white.png', height: 22),
              ),
        body: DecoratedBox(
          decoration: BoxDecoration(
            gradient: fullscreen
                ? null
                : const LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [Color(0xFF0D1430), Color(0xFF1B2A66)],
                  ),
          ),
          child: SafeArea(
          top: !fullscreen,
          bottom: !fullscreen,
          left: !fullscreen,
          right: !fullscreen,
          child: switch (this) {
            _ when _loading => const Center(
              child: BrandLoader(size: 64, color: Colors.white),
            ),
            _ when _finished => _FinishedView(
              onAgain: _watchAgain,
              onBack: () => context.pop(),
            ),
            _ when _refusal != null => _RefusalView(
              code: _refusal!,
              onRetry: () {
                setState(() {
                  _refusal = null;
                  _loading = true;
                });
                _start();
              },
            ),
            _ => _playerBody(l, fullscreen),
          },
          ),
        ),
      ),
    );
  }

  Widget _playerBody(L10n l, bool fullscreen) {
    final controller = _controller;
    final telemetry = _telemetry;
    if (controller == null || telemetry == null) return const SizedBox.shrink();

    return Stack(
      children: [
        Center(
          child: switch (controller.kind) {
            PlaybackKind.vdocipher => AspectRatio(
              aspectRatio: playerBoxAspect(controller.sessionAspectRatio),
              child: _vdoPlayer(controller, telemetry, fullscreen),
            ),
            PlaybackKind.local => LocalPlayerView(
              url: controller.sessionUrl!,
              watermark: controller.sessionWatermark,
              resumePositionSeconds: _resumeSeconds,
              paused: _blockedByCapture,
              fullscreen: fullscreen,
              onToggleFullscreen: () => _toggleFullscreen(fullscreen),
              onShape: _onShape,
              onSnapshot: (snap) => _onSnapshot(telemetry, snap),
              onError: (code, message) =>
                  controller.reportPlayerError(code, message: message),
            ),
          },
        ),
        if (_blockedByCapture)
          Positioned.fill(
            child: ColoredBox(
              color: const Color(0xFF141E42),
              child: Center(
                child: Padding(
                  padding: const EdgeInsets.all(28),
                  child: Text(
                    l.captureBlocked,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 16,
                      height: 1.8,
                    ),
                  ),
                ),
              ),
            ),
          ),
      ],
    );
  }

  Widget _vdoPlayer(
    PlaybackSessionController controller,
    PlaybackTelemetryBridge telemetry,
    bool fullscreen,
  ) {
    return VdoPlayer(
      aspectRatio: playerBoxAspect(controller.sessionAspectRatio),
      // VdoCipher draws its own full-screen button and leaves the resizing to the app.
      onFullscreenChange: (wanted) {
        if (wanted != fullscreen) _toggleFullscreen(fullscreen);
      },
      embedInfo: EmbedInfo.streaming(
        otp: controller.sessionOtp!,
        playbackInfo: controller.sessionPlaybackInfo!,
        // Start where the viewer stopped, and play. Seeking once the duration was known
        // used to interrupt VdoCipher's own autoplay, so the first press of play did
        // nothing visible and students pressed it twice (client, 2026-12-15).
        embedInfoOptions: EmbedInfoOptions(
          startPosition:
              _resumeSeconds > 0 ? Duration(seconds: _resumeSeconds) : null,
          autoplay: true,
        ),
      ),
      onPlayerCreated: (player) {
        _player = player;
        if (_vdoListenerAttached) return;
        _vdoListenerAttached = true;
        // VdoPlayerController is a ValueNotifier, so this is where the DRM path's telemetry
        // comes from. It was never attached before, which is why no session it opened ever
        // sent a single event.
        player.addListener(() {
          final v = player.value;
          _onSnapshot(
            telemetry,
            PlayerSnapshot(
              position: v.position,
              duration: v.duration,
              isPlaying: v.isPlaying,
              isEnded: v.isEnded,
            ),
          );
        });
      },
      onError: (error) => controller.reportPlayerError(
        error.code.toString(),
        message: error.message,
      ),
    );
  }
}

class _FinishedView extends StatelessWidget {
  const _FinishedView({required this.onAgain, required this.onBack});

  final VoidCallback onAgain;
  final VoidCallback onBack;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const BrandMark(size: 64),
            const SizedBox(height: 18),
            Text(
              l.playerFinished,
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 18,
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 24),
            FilledButton.icon(
              onPressed: onAgain,
              icon: const Icon(Icons.replay_rounded),
              label: Text(l.playerWatchAgain),
              style: FilledButton.styleFrom(
                backgroundColor: BrandColors.gold,
                foregroundColor: BrandColors.ink,
                shape: const StadiumBorder(),
                padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 12),
              ),
            ),
            const SizedBox(height: 10),
            TextButton(
              onPressed: onBack,
              style: TextButton.styleFrom(foregroundColor: Colors.white70),
              child: Text(l.playerBack),
            ),
          ],
        ),
      ),
    );
  }
}

class _RefusalView extends StatelessWidget {
  const _RefusalView({required this.code, required this.onRetry});

  final ApiErrorCode code;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final recovery = code.recovery;

    // The four capability-gate codes cannot happen in the app: they mean the BaytaraApp/1
    // marker went missing from the User-Agent. Saying so beats a generic apology, because
    // the person seeing it is far more likely to be us than a learner.
    final message = code.indicatesMissingAppUserAgent
        ? 'Client configuration error (${code.wire}).'
        : code.message(l);

    final (actionLabel, route) = switch (recovery) {
      PlaybackRecovery.signIn => (l.authSignIn, '/auth'),
      PlaybackRecovery.phoneGate => (l.phoneSave, '/auth/phone'),
      PlaybackRecovery.devices => (l.devicesTitle, '/account/devices'),
      PlaybackRecovery.reAuth => (l.authSignIn, '/auth'),
      // errNeedsBaytarian above already carries the sentence; the button is the step.
      PlaybackRecovery.verify => (l.verifyNow, '/verify'),
      // Buying and renewing are website-only, so there is no button: the notice below says
      // so, without a link. See purchase_availability.dart.
      _ => (null, null),
    };
    // On iOS the sentence above is the whole answer: nothing about buying, even that it is
    // not possible here.
    final mustBuyElsewhere = !StoreRules.readerMode &&
        (recovery == PlaybackRecovery.purchase ||
            recovery == PlaybackRecovery.renew);

    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            // A lock only where access is the problem; anything else is a hitch.
            Icon(
              switch (recovery) {
                PlaybackRecovery.purchase ||
                PlaybackRecovery.renew ||
                PlaybackRecovery.verify ||
                PlaybackRecovery.signIn =>
                  Icons.lock_outline,
                PlaybackRecovery.retryLater => Icons.refresh_rounded,
                _ => Icons.info_outline_rounded,
              },
              color: Colors.white54,
              size: 34,
            ),
            const SizedBox(height: 18),
            Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 15,
                height: 1.9,
              ),
            ),
            if (mustBuyElsewhere) ...[
              const SizedBox(height: 12),
              Text(
                PurchaseAvailability.unavailableNotice(l),
                textAlign: TextAlign.center,
                style: const TextStyle(
                  color: Colors.white70,
                  fontSize: 13,
                  height: 1.8,
                ),
              ),
            ],
            const SizedBox(height: 24),
            if (actionLabel != null && route != null)
              FilledButton(
                onPressed: () => context.push(route),
                child: Text(actionLabel),
              )
            else if (recovery == PlaybackRecovery.retryLater)
              OutlinedButton(
                onPressed: onRetry,
                style: OutlinedButton.styleFrom(
                  foregroundColor: BrandColors.gold,
                ),
                child: Text(l.commonRetry),
              ),
          ],
        ),
      ),
    );
  }
}
