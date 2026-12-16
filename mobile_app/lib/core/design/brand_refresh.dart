// Pull to refresh with the Baytara mark instead of Material's spinner.
//
// The book opens with the finger and the face fills in as the pull reaches the point where
// letting go refreshes; while the refresh runs, the mark plays the loader from its finished
// state, so nothing jumps.
//
// Learned the hard way in the Loay app: RefreshIndicator reports `canceled` or `done` and
// never an idle state after either, so a disc shown "unless done" stayed on screen after a
// short pull. The disc here shows only for the four live states, and the measured pull is
// reset on the two ending ones.
import 'package:flutter/material.dart';

import '../theme/tokens.dart';
import 'brand_loader.dart';

class BrandRefresh extends StatefulWidget {
  const BrandRefresh({super.key, required this.onRefresh, required this.child});

  final RefreshCallback onRefresh;
  final Widget child;

  @override
  State<BrandRefresh> createState() => _BrandRefreshState();
}

/// The states in which the disc is on screen. Anything else hides it.
const _live = {
  RefreshIndicatorStatus.drag,
  RefreshIndicatorStatus.armed,
  RefreshIndicatorStatus.snap,
  RefreshIndicatorStatus.refresh,
};

class _BrandRefreshState extends State<BrandRefresh> {
  RefreshIndicatorStatus? _status;

  /// The pull as a fraction of the distance that arms a refresh. Only the disc listens.
  final _pull = ValueNotifier<double>(0);
  double _overscroll = 0;

  @override
  void dispose() {
    _pull.dispose();
    super.dispose();
  }

  void _onStatus(RefreshIndicatorStatus? status) {
    setState(() => _status = status);
    if (status == RefreshIndicatorStatus.canceled ||
        status == RefreshIndicatorStatus.done) {
      _overscroll = 0;
      _pull.value = 0;
    }
  }

  bool _onScroll(ScrollNotification n) {
    if (n.depth != 0 || n.metrics.axis != Axis.vertical) return false;
    // The distance at which Material arms a refresh: a quarter of the viewport, divided
    // by its 1.5 drag factor.
    final arm = n.metrics.viewportDimension / 6;
    if (n is ScrollStartNotification) {
      _overscroll = 0;
    } else if (n is OverscrollNotification && n.overscroll < 0) {
      _overscroll -= n.overscroll; // clamping physics (Android): the pull is overscroll
    } else if (n is ScrollUpdateNotification) {
      if (n.metrics.pixels < n.metrics.minScrollExtent) {
        _overscroll = n.metrics.minScrollExtent - n.metrics.pixels; // bouncing (iOS)
      } else if ((n.scrollDelta ?? 0) > 0 && _overscroll > 0) {
        _overscroll = (_overscroll - n.scrollDelta!).clamp(0.0, double.infinity);
      }
    }
    if (arm > 0) _pull.value = (_overscroll / arm).clamp(0.0, 1.0);
    return false;
  }

  @override
  Widget build(BuildContext context) {
    // RefreshIndicator reports `drag` as soon as a scroll starts at the top, even one going
    // down the page; that flashed the disc until the finger lifted. Shown only once the
    // pull is real, or the refresh is armed or running.
    final shown = _live.contains(_status) &&
        (_status != RefreshIndicatorStatus.drag || _pull.value > 0.08);
    final loading = _status == RefreshIndicatorStatus.snap ||
        _status == RefreshIndicatorStatus.refresh;
    return Stack(
      children: [
        NotificationListener<ScrollNotification>(
          onNotification: _onScroll,
          child: RefreshIndicator.noSpinner(
            onRefresh: widget.onRefresh,
            onStatusChange: _onStatus,
            child: widget.child,
          ),
        ),
        Positioned(
          top: 0,
          left: 0,
          right: 0,
          child: IgnorePointer(
            child: ValueListenableBuilder<double>(
              valueListenable: _pull,
              builder: (context, pull, _) {
                final visible = shown ||
                    (_status == RefreshIndicatorStatus.drag && pull > 0.08);
                return AnimatedOpacity(
                opacity: visible ? 1 : 0,
                duration: const Duration(milliseconds: 160),
                child: AnimatedScale(
                  scale: visible ? 1 : 0.6,
                  duration: const Duration(milliseconds: 200),
                  child: Padding(
                    padding: EdgeInsets.only(top: 12 + 22 * (loading ? 1 : pull)),
                    child: Center(child: _Disc(pull: pull, loading: loading)),
                  ),
                ),
              );
              },
            ),
          ),
        ),
      ],
    );
  }
}

class _Disc extends StatelessWidget {
  const _Disc({required this.pull, required this.loading});

  final double pull;
  final bool loading;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 46,
      height: 46,
      padding: const EdgeInsets.all(9),
      decoration: BoxDecoration(
        color: BrandColors.surface,
        shape: BoxShape.circle,
        border: Border.all(color: BrandColors.line),
        boxShadow: const [
          BoxShadow(color: Color(0x261E2A5E), blurRadius: 12, offset: Offset(0, 4)),
        ],
      ),
      child: loading
          ? const BrandLoader(size: 28, color: BrandColors.accent, from: kMarkWholeAt)
          : CustomPaint(
              painter: BrandMarkPainter(pullFrame(pull), color: BrandColors.accent),
            ),
    );
  }
}
