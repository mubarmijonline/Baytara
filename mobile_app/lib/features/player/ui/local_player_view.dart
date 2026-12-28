// The player for self-hosted lessons.
//
// Delivery is AES-128 encrypted HLS from our own server. Every playlist, segment and key
// URI carries the signed token minted by POST /video/playback, so this widget does not
// authenticate anything and does not touch key material: it is handed one master playlist
// URL and ExoPlayer/AVPlayer does the rest.
//
// What this widget IS responsible for is the watermark. On the DRM path VdoCipher bakes the
// viewer's identity into the picture server-side; on this path the server sends the text and
// says plainly that our player renders it (backend/app/api/v1/video.py). Skipping it would
// ship the self-hosted path with strictly weaker attribution than the DRM one, on exactly
// the videos we host ourselves.
import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';

import '../../../core/design/brand_loader.dart';
import '../../../core/i18n/app_localizations.dart';
import '../../../core/theme/tokens.dart';
import '../application/telemetry_bridge.dart';

/// Playback speeds offered, and the one chosen last. A new controller starts at 1x, so the
/// choice is re-applied to every lesson opened in this run of the app.
const kPlayerSpeeds = [0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0];
double _lastSpeed = 1.0;

/// How long the controls stay up while a lesson plays untouched.
const kControlsHideAfter = Duration(seconds: 4);

/// Seconds a skip button or a double tap moves.
const kSkipSeconds = 10;

class LocalPlayerView extends StatefulWidget {
  const LocalPlayerView({
    super.key,
    required this.url,
    required this.onSnapshot,
    required this.onError,
    this.watermark,
    this.resumePositionSeconds = 0,
    this.paused = false,
    this.fullscreen = false,
    this.onToggleFullscreen,
    this.onShape,
  });

  /// Absolute master playlist URL, token already in the query.
  final String url;

  /// Viewer text drawn over the picture. Null only if the server sent none.
  final String? watermark;

  /// Where the server says this viewer stopped last time.
  final int resumePositionSeconds;

  /// Every value change from the player, adapted for the telemetry rules.
  final void Function(PlayerSnapshot) onSnapshot;

  /// A playback failure, reported to the server as `player_error`.
  final void Function(String code, String? message) onError;

  /// The capture guard is holding playback down. Nothing may play while this is true.
  final bool paused;

  /// Whether the screen is showing the video full screen; picks the button's icon.
  final bool fullscreen;

  /// The full-screen button. Hidden when null.
  final VoidCallback? onToggleFullscreen;

  /// Width over height, told once the video is open.
  final ValueChanged<double>? onShape;

  @override
  State<LocalPlayerView> createState() => _LocalPlayerViewState();
}

class _LocalPlayerViewState extends State<LocalPlayerView> with WidgetsBindingObserver {
  VideoPlayerController? _controller;
  Timer? _watermarkTimer;

  /// Which of the anchor points the watermark currently sits on. It moves so that a crop or
  /// an overlay placed once cannot keep it off the recording for a whole lesson.
  int _watermarkSlot = 0;

  bool _ready = false;
  String? _failure;

  /// Errors are reported once. `VideoPlayerValue` keeps `hasError` set, and the listener
  /// fires repeatedly, so without this one broken stream becomes a stream of events.
  bool _errorReported = false;

  /// The last good position: after an error the controller's own position is back at 0,
  /// and "try again" must not send the viewer to the start of the lesson.
  Duration _lastPosition = Duration.zero;

  bool _controlsShown = true;
  Timer? _hideTimer;
  bool _menuOpen = false;
  bool _dragging = false;

  /// The skip badge after a double tap: -1 back, 1 forward, 0 none.
  int _skipBadge = 0;
  int _skipCount = 0;
  int _skipTaps = 0;
  Timer? _skipBadgeTimer;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _open(Duration(seconds: widget.resumePositionSeconds));
    _watermarkTimer = Timer.periodic(const Duration(seconds: 17), (_) {
      if (mounted) setState(() => _watermarkSlot++);
    });
  }

  Future<void> _open(Duration at) async {
    final controller = VideoPlayerController.networkUrl(Uri.parse(widget.url));
    _controller = controller;
    controller.addListener(_onValue);
    try {
      await controller.initialize();
      if (!mounted || _controller != controller) return;
      if (at > Duration.zero) await controller.seekTo(at);
      await controller.setPlaybackSpeed(_lastSpeed);
      if (!mounted || _controller != controller) return;
      setState(() => _ready = true);
      if (controller.value.aspectRatio > 0) widget.onShape?.call(controller.value.aspectRatio);
      // Opening a lesson is the viewer asking to watch it. Waiting for a second press on
      // play is what made students press it twice (client, 2026-12-15). The resume seek is
      // done and awaited first, so nothing interrupts the start.
      if (!widget.paused) {
        await controller.play();
        _scheduleHide();
      }
    } catch (e) {
      if (!mounted || _controller != controller) return;
      setState(() => _failure = e.toString());
      _report('open_failed', e.toString());
    }
  }

  void _onValue() {
    final v = _controller?.value;
    if (v == null) return;

    if (v.hasError) {
      _report('playback_failed', v.errorDescription);
      if (mounted && _failure == null) {
        setState(() => _failure = v.errorDescription ?? 'playback_failed');
      }
      return;
    }

    if (!v.isInitialized) return;
    if (v.position > Duration.zero) _lastPosition = v.position;

    widget.onSnapshot(
      PlayerSnapshot(
        position: v.position,
        duration: v.duration,
        isPlaying: v.isPlaying,
        isEnded: v.isCompleted,
      ),
    );

    if (mounted) setState(() {});
  }

  void _report(String code, String? message) {
    if (_errorReported) return;
    _errorReported = true;
    widget.onError(code, message);
  }

  /// Opens the stream again from where it broke. The token in the URL is still the one
  /// the server minted for this session; nothing is authorised here.
  Future<void> _retry() async {
    final old = _controller;
    _controller = null;
    old?.removeListener(_onValue);
    setState(() {
      _failure = null;
      _ready = false;
      _errorReported = false;
    });
    if (old != null) unawaited(old.dispose());
    await _open(_lastPosition);
  }

  @override
  void didUpdateWidget(LocalPlayerView old) {
    super.didUpdateWidget(old);
    // The guard came down mid-lesson. Pausing here rather than only covering the surface
    // means the audio stops too, which is the half a screen recorder would otherwise keep.
    if (widget.paused && !old.paused) {
      _controller?.pause();
      _showControls(hideLater: false);
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Leaving the app pauses the lesson; it never plays on behind another app or the lock
    // screen, and the viewer resumes it themselves.
    if (state != AppLifecycleState.resumed) {
      _controller?.pause();
      _hideTimer?.cancel();
      if (mounted) setState(() => _controlsShown = true);
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _watermarkTimer?.cancel();
    _hideTimer?.cancel();
    _skipBadgeTimer?.cancel();
    final controller = _controller;
    _controller = null;
    if (controller != null) {
      controller.removeListener(_onValue);
      controller.pause();
      // Released after this frame, so no frame draws a texture that is already gone (the
      // Loay app's black flash on leaving a lesson).
      WidgetsBinding.instance.addPostFrameCallback((_) => controller.dispose());
    }
    super.dispose();
  }

  // ---- controls ----

  void _scheduleHide() {
    _hideTimer?.cancel();
    final v = _controller?.value;
    if (v == null || !v.isPlaying || _dragging || _menuOpen) return;
    _hideTimer = Timer(kControlsHideAfter, () {
      if (mounted && !_dragging && !_menuOpen && (_controller?.value.isPlaying ?? false)) {
        setState(() => _controlsShown = false);
      }
    });
  }

  void _showControls({bool hideLater = true}) {
    if (!_controlsShown) setState(() => _controlsShown = true);
    if (hideLater) {
      _scheduleHide();
    } else {
      _hideTimer?.cancel();
    }
  }

  void _toggleControls() {
    if (_controlsShown) {
      _hideTimer?.cancel();
      setState(() => _controlsShown = false);
    } else {
      _showControls();
    }
  }

  void _togglePlay() {
    final controller = _controller;
    if (controller == null || widget.paused) return;
    if (controller.value.isPlaying) {
      controller.pause();
      _showControls(hideLater: false);
    } else {
      if (controller.value.isCompleted) controller.seekTo(Duration.zero);
      controller.play();
      _showControls();
    }
  }

  void _skip(int direction) {
    final controller = _controller;
    if (controller == null) return;
    final v = controller.value;
    final target = v.position + Duration(seconds: kSkipSeconds * direction);
    controller.seekTo(target < Duration.zero
        ? Duration.zero
        : (target > v.duration ? v.duration : target));
  }

  void _doubleTapSkip(int direction) {
    _skip(direction);
    _skipBadgeTimer?.cancel();
    setState(() {
      // Taps in a row on the same side add up, as the badge says: 10, 20, 30 seconds.
      _skipCount = _skipBadge == direction ? _skipCount + 1 : 1;
      _skipBadge = direction;
      _skipTaps++;
    });
    _skipBadgeTimer = Timer(const Duration(milliseconds: 900), () {
      if (mounted) setState(() => _skipBadge = 0);
    });
  }

  Future<void> _setSpeed(double speed) async {
    _lastSpeed = speed;
    await _controller?.setPlaybackSpeed(speed);
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final controller = _controller;
    final v = controller?.value;
    final ratio = (v != null && v.isInitialized && v.aspectRatio > 0) ? v.aspectRatio : 16 / 9;

    return AspectRatio(
      aspectRatio: ratio,
      child: ClipRect(
        child: Stack(
          fit: StackFit.expand,
          children: [
            const DecoratedBox(decoration: BoxDecoration(gradient: BrandGradients.darkPanel)),
            if (controller != null && _ready) VideoPlayer(controller),
            if (_failure != null)
              _FailurePanel(onRetry: _retry)
            else if (!_ready)
              const Center(child: BrandLoader(size: 56, color: Colors.white))
            else
              ..._controlsLayer(context, controller!),
            if (widget.watermark != null)
              _Watermark(text: widget.watermark!, slot: _watermarkSlot),
          ],
        ),
      ),
    );
  }

  List<Widget> _controlsLayer(BuildContext context, VideoPlayerController controller) {
    final v = controller.value;
    final shown = _controlsShown || !v.isPlaying;
    // Physical sides, not reading direction: the seek bar runs left to right in every
    // language (as on YouTube in Arabic), so back is on the left and forward on the right.
    return [
      // Taps: three zones beside the buttons, never around them, so a button press is not
      // held back waiting to see whether it was a double tap.
      Directionality(
        textDirection: TextDirection.ltr,
        child: Row(
          children: [
            _TapZone(flex: 2, onTap: _toggleControls, onDoubleTap: () => _doubleTapSkip(-1)),
            _TapZone(flex: 1, onTap: _toggleControls, onDoubleTap: _togglePlay),
            _TapZone(flex: 2, onTap: _toggleControls, onDoubleTap: () => _doubleTapSkip(1)),
          ],
        ),
      ),
      // The shade covers the whole picture, edge to edge. Inside the safe-area padding it
      // stopped short of the video on every side (client, 2026-12-16, edge-display phone).
      IgnorePointer(
        child: AnimatedOpacity(
          opacity: shown ? 1 : 0,
          duration: const Duration(milliseconds: 220),
          child: const _Scrim(),
        ),
      ),
      if (_skipBadge != 0)
        Positioned.fill(
          child: IgnorePointer(
            child: _SkipRipple(
              key: ValueKey(_skipTaps),
              forward: _skipBadge > 0,
              seconds: kSkipSeconds * _skipCount,
            ),
          ),
        ),
      IgnorePointer(
        ignoring: !shown,
        child: AnimatedOpacity(
          opacity: shown ? 1 : 0,
          duration: const Duration(milliseconds: 220),
          child: SafeArea(
            top: widget.fullscreen,
            bottom: widget.fullscreen,
            left: widget.fullscreen,
            right: widget.fullscreen,
            minimum: const EdgeInsets.all(4),
            child: Directionality(
              textDirection: TextDirection.ltr,
              child: Stack(
                children: [
                  const Positioned(
                    top: 10,
                    left: 12,
                    child: IgnorePointer(child: BrandMark(size: 26, color: Color(0xE6FFFFFF))),
                  ),
                  Center(
                    child: _CentreButtons(
                      playing: v.isPlaying,
                      buffering: v.isBuffering,
                      onPlay: _togglePlay,
                      onBack: () => _skip(-1),
                      onForward: () => _skip(1),
                    ),
                  ),
                  Positioned(
                    left: 8,
                    right: 8,
                    bottom: 2,
                    child: _BottomBar(
                      controller: controller,
                      speed: _lastSpeed,
                      onSpeed: _setSpeed,
                      onMenu: (open) {
                        _menuOpen = open;
                        open ? _hideTimer?.cancel() : _scheduleHide();
                      },
                      onDrag: (dragging) {
                        _dragging = dragging;
                        dragging ? _hideTimer?.cancel() : _scheduleHide();
                      },
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
      // Always on screen, never faded with the rest: students who could not find it said
      // the player had no full screen (the Loay app's lesson, 0087902).
      if (widget.onToggleFullscreen != null)
        Positioned(
          top: widget.fullscreen ? 12 : 4,
          right: widget.fullscreen ? 12 : 4,
          child: _RoundButton(
            size: 40,
            icon: widget.fullscreen ? Icons.fullscreen_exit_rounded : Icons.fullscreen_rounded,
            onTap: widget.onToggleFullscreen!,
          ),
        ),
    ];
  }
}

class _TapZone extends StatelessWidget {
  const _TapZone({required this.flex, required this.onTap, required this.onDoubleTap});

  final int flex;
  final VoidCallback onTap;
  final VoidCallback onDoubleTap;

  @override
  Widget build(BuildContext context) => Expanded(
        flex: flex,
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTap: onTap,
          onDoubleTap: onDoubleTap,
        ),
      );
}

/// Dark at the top and bottom where the controls sit, clear in the middle.
class _Scrim extends StatelessWidget {
  const _Scrim();

  @override
  Widget build(BuildContext context) => const SizedBox.expand(
        child: DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [Color(0xA60D1430), Color(0x000D1430), Color(0x000D1430), Color(0xD90D1430)],
              stops: [0, 0.28, 0.6, 1],
            ),
          ),
        ),
      );
}

class _RoundButton extends StatelessWidget {
  const _RoundButton({required this.icon, required this.onTap, this.size = 48});

  final IconData icon;
  final VoidCallback onTap;
  final double size;

  @override
  Widget build(BuildContext context) => Material(
        color: const Color(0x590D1430),
        shape: const CircleBorder(side: BorderSide(color: Color(0x33FFFFFF))),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: SizedBox.square(
            dimension: size,
            child: Icon(icon, color: Colors.white, size: size * 0.56),
          ),
        ),
      );
}

class _CentreButtons extends StatelessWidget {
  const _CentreButtons({
    required this.playing,
    required this.buffering,
    required this.onPlay,
    required this.onBack,
    required this.onForward,
  });

  final bool playing;
  final bool buffering;
  final VoidCallback onPlay;
  final VoidCallback onBack;
  final VoidCallback onForward;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        _RoundButton(icon: Icons.replay_10_rounded, onTap: onBack),
        const SizedBox(width: 28),
        GestureDetector(
          onTap: onPlay,
          child: Container(
            width: 72,
            height: 72,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              gradient: BrandGradients.darkPanel,
              border: Border.all(color: BrandColors.gold, width: 2),
              boxShadow: const [
                BoxShadow(color: Color(0x66000000), blurRadius: 18, offset: Offset(0, 6)),
              ],
            ),
            child: buffering
                ? const Padding(
                    padding: EdgeInsets.all(14),
                    child: BrandLoader(color: Colors.white, from: kMarkWholeAt),
                  )
                : Icon(
                    playing ? Icons.pause_rounded : Icons.play_arrow_rounded,
                    color: Colors.white,
                    size: 42,
                  ),
          ),
        ),
        const SizedBox(width: 28),
        _RoundButton(icon: Icons.forward_10_rounded, onTap: onForward),
      ],
    );
  }
}

/// Double-tap feedback: a soft half-disc against the tapped edge, three arrows lighting in
/// turn toward the direction of the skip, and how far it went. Restarted on every tap.
class _SkipRipple extends StatefulWidget {
  const _SkipRipple({super.key, required this.forward, required this.seconds});

  final bool forward;
  final int seconds;

  @override
  State<_SkipRipple> createState() => _SkipRippleState();
}

class _SkipRippleState extends State<_SkipRipple> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 750),
  )..forward();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final still = MediaQuery.disableAnimationsOf(context);
    final l = L10n.of(context);
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    // Arabic counts: 10 ثوانٍ, then 20 ثانية and up.
    final unit = isArabic && widget.seconds > 10 ? l.playerSecondsMany : l.playerSecondsFew;
    return LayoutBuilder(builder: (context, box) {
      final r = box.maxHeight * 0.95;
      return AnimatedBuilder(
        animation: _c,
        builder: (context, _) {
          final t = still ? 1.0 : _c.value;
          final fadeOut = still ? 1.0 : (1 - Curves.easeIn.transform(((t - 0.7) / 0.3).clamp(0.0, 1.0)));
          return Opacity(
            opacity: fadeOut,
            child: Stack(
              children: [
                Positioned(
                  top: (box.maxHeight - r * 2) / 2,
                  left: widget.forward ? null : -r * 0.9,
                  right: widget.forward ? -r * 0.9 : null,
                  child: Container(
                    width: r * 2,
                    height: r * 2,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: Colors.white.withValues(alpha: 0.10 + 0.06 * (1 - t)),
                    ),
                  ),
                ),
                Positioned(
                  top: 0,
                  bottom: 0,
                  left: widget.forward ? null : 0,
                  right: widget.forward ? 0 : null,
                  width: r * 1.1,
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Directionality(
                        textDirection: widget.forward ? TextDirection.ltr : TextDirection.rtl,
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            for (var i = 0; i < 3; i++)
                              Opacity(
                                opacity: still
                                    ? 1
                                    : (0.25 + 0.75 * _pulse(t, i)).clamp(0.0, 1.0),
                                child: Transform.flip(
                                  flipX: !widget.forward,
                                  child: const Icon(Icons.play_arrow_rounded,
                                      color: Colors.white, size: 22),
                                ),
                              ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '${widget.seconds} $unit',
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 13,
                          fontWeight: FontWeight.w700,
                          shadows: [Shadow(color: Color(0x80000000), blurRadius: 4)],
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          );
        },
      );
    });
  }

  /// Each arrow peaks in turn, toward the skip.
  static double _pulse(double t, int i) {
    final centre = 0.15 + i * 0.2;
    final d = (t - centre).abs();
    return (1 - d / 0.2).clamp(0.0, 1.0);
  }
}

String clockText(Duration d) {
  final total = math.max(0, d.inSeconds);
  final h = total ~/ 3600;
  final m = (total % 3600) ~/ 60;
  final s = total % 60;
  final mm = m.toString().padLeft(2, '0');
  final ss = s.toString().padLeft(2, '0');
  return h > 0 ? '$h:$mm:$ss' : '$mm:$ss';
}

class _BottomBar extends StatelessWidget {
  const _BottomBar({
    required this.controller,
    required this.speed,
    required this.onSpeed,
    required this.onMenu,
    required this.onDrag,
  });

  final VideoPlayerController controller;
  final double speed;
  final ValueChanged<double> onSpeed;
  final ValueChanged<bool> onMenu;
  final ValueChanged<bool> onDrag;

  @override
  Widget build(BuildContext context) {
    final v = controller.value;
    const time = TextStyle(
      color: Colors.white,
      fontSize: 12,
      fontWeight: FontWeight.w600,
      fontFeatures: [FontFeature.tabularFigures()],
    );
    return Row(
      children: [
        Text(clockText(v.position), style: time),
        Expanded(child: SeekBar(controller: controller, onDrag: onDrag)),
        Text(clockText(v.duration), style: time),
        const SizedBox(width: 4),
        PopupMenuButton<double>(
          tooltip: L10n.of(context).playerSpeed,
          initialValue: speed,
          color: const Color(0xF20D1430),
          onOpened: () => onMenu(true),
          onCanceled: () => onMenu(false),
          onSelected: (s) {
            onMenu(false);
            onSpeed(s);
          },
          itemBuilder: (_) => [
            for (final s in kPlayerSpeeds)
              PopupMenuItem(
                value: s,
                child: Text(
                  '${_speedLabel(s)}x',
                  style: TextStyle(
                    color: s == speed ? BrandColors.gold : Colors.white,
                    fontWeight: s == speed ? FontWeight.w700 : FontWeight.w500,
                  ),
                ),
              ),
          ],
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
            margin: const EdgeInsets.symmetric(vertical: 8),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: speed == 1 ? const Color(0x66FFFFFF) : BrandColors.gold),
            ),
            child: Text('${_speedLabel(speed)}x',
                style: TextStyle(
                  color: speed == 1 ? Colors.white : BrandColors.gold,
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                )),
          ),
        ),
      ],
    );
  }

  static String _speedLabel(double s) =>
      s == s.roundToDouble() ? s.toStringAsFixed(0) : s.toString();
}

/// The seek bar: a 44 px touch strip around a thin track, a gold thumb, and the target time
/// shown while dragging. It seeks once, on release: every seek is a new request for the
/// stream, and seeking on each drag update floods it. Never at the very bottom edge in full
/// screen, where on iPhone a swipe would switch apps instead (the Loay app's lesson).
class SeekBar extends StatefulWidget {
  const SeekBar({super.key, required this.controller, required this.onDrag});

  final VideoPlayerController controller;
  final ValueChanged<bool> onDrag;

  @override
  State<SeekBar> createState() => _SeekBarState();
}

class _SeekBarState extends State<SeekBar> {
  double? _dragFraction;

  double _fractionAt(Offset local, double width) =>
      width <= 0 ? 0 : (local.dx / width).clamp(0.0, 1.0);

  void _seekTo(double fraction) {
    final d = widget.controller.value.duration;
    widget.controller.seekTo(d * fraction);
  }

  @override
  Widget build(BuildContext context) {
    final v = widget.controller.value;
    final total = v.duration.inMilliseconds;
    final played = total <= 0 ? 0.0 : (v.position.inMilliseconds / total).clamp(0.0, 1.0);
    var buffered = 0.0;
    for (final r in v.buffered) {
      if (total > 0) buffered = math.max(buffered, r.end.inMilliseconds / total);
    }
    final shown = _dragFraction ?? played;

    return LayoutBuilder(builder: (context, box) {
      final width = box.maxWidth - 20;
      return GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTapUp: (d) => _seekTo(_fractionAt(d.localPosition - const Offset(10, 0), width)),
        onHorizontalDragStart: (d) {
          widget.onDrag(true);
          setState(() => _dragFraction = _fractionAt(d.localPosition - const Offset(10, 0), width));
        },
        onHorizontalDragUpdate: (d) => setState(
            () => _dragFraction = _fractionAt(d.localPosition - const Offset(10, 0), width)),
        onHorizontalDragEnd: (_) {
          final f = _dragFraction;
          setState(() => _dragFraction = null);
          widget.onDrag(false);
          if (f != null) _seekTo(f);
        },
        onHorizontalDragCancel: () {
          setState(() => _dragFraction = null);
          widget.onDrag(false);
        },
        child: SizedBox(
          height: 44,
          child: Stack(
            clipBehavior: Clip.none,
            children: [
              Positioned.fill(
                left: 10,
                right: 10,
                child: CustomPaint(
                  painter: _SeekPainter(
                    played: shown,
                    buffered: buffered.clamp(0.0, 1.0),
                    dragging: _dragFraction != null,
                  ),
                ),
              ),
              if (_dragFraction != null)
                Positioned(
                  left: 10 + width * _dragFraction! - 32,
                  bottom: 38,
                  child: Container(
                    width: 64,
                    padding: const EdgeInsets.symmetric(vertical: 4),
                    decoration: BoxDecoration(
                      color: const Color(0xF20D1430),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: BrandColors.gold),
                    ),
                    child: Text(
                      clockText(v.duration * _dragFraction!),
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                          color: Colors.white, fontSize: 13, fontWeight: FontWeight.w700),
                    ),
                  ),
                ),
            ],
          ),
        ),
      );
    });
  }
}

class _SeekPainter extends CustomPainter {
  _SeekPainter({required this.played, required this.buffered, required this.dragging});

  final double played;
  final double buffered;
  final bool dragging;

  @override
  void paint(Canvas canvas, Size size) {
    final y = size.height / 2;
    final h = dragging ? 6.0 : 4.0;
    RRect bar(double to) => RRect.fromRectAndRadius(
        Rect.fromLTWH(0, y - h / 2, size.width * to, h), Radius.circular(h));
    canvas.drawRRect(bar(1), Paint()..color = const Color(0x33FFFFFF));
    canvas.drawRRect(bar(buffered), Paint()..color = const Color(0x59FFFFFF));
    canvas.drawRRect(bar(played), Paint()..color = BrandColors.gold);
    final c = Offset(size.width * played, y);
    canvas.drawCircle(c, dragging ? 10 : 7, Paint()..color = BrandColors.gold);
    canvas.drawCircle(c, dragging ? 4 : 3, Paint()..color = Colors.white);
  }

  @override
  bool shouldRepaint(_SeekPainter old) =>
      old.played != played || old.buffered != buffered || old.dragging != dragging;
}

class _FailurePanel extends StatelessWidget {
  const _FailurePanel({required this.onRetry});

  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.wifi_off_rounded, color: Colors.white70, size: 34),
          const SizedBox(height: 12),
          OutlinedButton(
            onPressed: onRetry,
            style: OutlinedButton.styleFrom(
              foregroundColor: Colors.white,
              side: const BorderSide(color: BrandColors.gold),
              shape: const StadiumBorder(),
            ),
            child: Text(l.commonRetry),
          ),
        ],
      ),
    );
  }
}

/// The viewer text, moved between anchor points every few seconds.
///
/// Deliberately readable rather than subtle: its whole job is to be legible in a recording
/// that someone else is watching. It is drawn last so nothing in the player covers it.
class _Watermark extends StatelessWidget {
  const _Watermark({required this.text, required this.slot});

  final String text;
  final int slot;

  static const _anchors = [
    Alignment(0.82, -0.78),
    Alignment(-0.82, 0.72),
    Alignment(0.78, 0.74),
    Alignment(-0.80, -0.76),
    Alignment.center,
  ];

  @override
  Widget build(BuildContext context) {
    return IgnorePointer(
      child: AnimatedAlign(
        alignment: _anchors[slot % _anchors.length],
        duration: const Duration(milliseconds: 900),
        curve: Curves.easeInOut,
        child: Padding(
          padding: const EdgeInsets.all(10),
          child: Text(
            text,
            textDirection: TextDirection.ltr,
            style: TextStyle(
              color: Colors.white.withValues(alpha: 0.42),
              fontSize: 11,
              height: 1.2,
              shadows: const [Shadow(color: Colors.black54, blurRadius: 3)],
            ),
          ),
        ),
      ),
    );
  }
}

