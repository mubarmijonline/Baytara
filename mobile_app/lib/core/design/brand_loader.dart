// The Baytara mark as the app's loading sign.
//
// The mark is an open book whose pages make an animal's face. It is drawn here from vector
// loops traced from the logo (brand_mark_paths.dart), not from the PNG, so it is sharp at
// 18 px on a button and at 120 px on the splash, and so its parts can move: the pages swing
// open from the spine, the face pieces come in one after another, a gold light crosses the
// finished mark, and the book closes again.
//
// One widget for every wait in the app. It sizes itself to its box (a SizedBox of 18 makes
// a button-sized loader), takes one colour (white on dark surfaces, the brand blue
// elsewhere), and stands still when the phone asks for reduced motion.
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import '../i18n/app_localizations.dart';
import '../theme/tokens.dart';
import 'brand_mark_paths.dart';

/// One moment of the mark.
@immutable
class MarkFrame {
  const MarkFrame({
    required this.open,
    required this.pieces,
    this.shine = -1,
    this.opacity = 1,
  });

  /// 0 the book shut on its spine, 1 lying open (the logo).
  final double open;

  /// How far each face piece has come in, 0..1, indexed like the loops after the pages.
  final List<double> pieces;

  /// Where the gold light is across the mark, 0..1; outside that range there is none.
  final double shine;

  final double opacity;

  /// The logo as it is printed: open, whole, no light.
  static final MarkFrame full = MarkFrame(
    open: 1,
    pieces: List.filled(kBrandMarkLoops.length - 1, 1),
  );
}

double _span(double t, double a, double b) =>
    ((t - a) / (b - a)).clamp(0.0, 1.0).toDouble();

/// Piece order after the pages: cheeks together, then the chin, then the small details.
const _pieceStart = [0.30, 0.30, 0.40, 0.46, 0.46, 0.46];

/// The loop, as a function of where it is in one cycle (0..1).
MarkFrame loaderFrame(double t) {
  t = t - t.floorToDouble();
  final closing = _span(t, 0.86, 1.0);
  final opening = Curves.easeOutCubic.transform(_span(t, 0.0, 0.32));
  final open = opening * (1 - Curves.easeInCubic.transform(closing));
  final pieces = <double>[
    for (var i = 0; i < kBrandMarkLoops.length - 1; i++)
      (Curves.easeOutBack
              .transform(_span(t, _pieceStart[math.min(i, _pieceStart.length - 1)],
                  _pieceStart[math.min(i, _pieceStart.length - 1)] + 0.16))
              .clamp(0.0, 1.2)
              .toDouble()) *
          (1 - closing),
  ];
  final shineT = _span(t, 0.62, 0.86);
  return MarkFrame(
    open: open,
    pieces: pieces,
    shine: shineT > 0 && shineT < 1 ? shineT : -1,
    opacity: 0.45 + 0.55 * math.min(opening, 1 - closing * 0.6),
  );
}

/// Where in the cycle the mark is whole and the light is about to cross it. Starting a
/// loader here continues from a finished logo without a jump (the splash, a refresh).
const double kMarkWholeAt = 0.62;

/// The mark following a pull, 0..1: the book opens with the finger, then the face fills in.
MarkFrame pullFrame(double p) {
  p = p.clamp(0.0, 1.0).toDouble();
  return MarkFrame(
    open: Curves.easeOut.transform(_span(p, 0.0, 0.6)),
    pieces: [
      for (var i = 0; i < kBrandMarkLoops.length - 1; i++)
        _span(p, 0.55 + 0.08 * math.min(i, 3), 0.75 + 0.08 * math.min(i, 3)),
    ],
    opacity: 0.4 + 0.6 * _span(p, 0.0, 0.5),
  );
}

class _MarkGeometry {
  _MarkGeometry._(this.pages, this.pieces, this.centres);

  final ui.Path pages;
  final List<ui.Path> pieces;
  final List<Offset> centres;

  static final instance = _build();

  static _MarkGeometry _build() {
    ui.Path loop(List<double> c) {
      final path = ui.Path()..moveTo(c[0], c[1]);
      for (var i = 2; i < c.length; i += 2) {
        path.lineTo(c[i], c[i + 1]);
      }
      return path..close();
    }

    final pieces = <ui.Path>[];
    final centres = <Offset>[];
    for (final c in kBrandMarkLoops.skip(1)) {
      pieces.add(loop(c));
      var x = 0.0, y = 0.0;
      for (var i = 0; i < c.length; i += 2) {
        x += c[i];
        y += c[i + 1];
      }
      centres.add(Offset(x / (c.length / 2), y / (c.length / 2)));
    }
    return _MarkGeometry._(loop(kBrandMarkLoops.first), pieces, centres);
  }
}

/// Paints one [MarkFrame] filling a square canvas.
class BrandMarkPainter extends CustomPainter {
  BrandMarkPainter(this.frame, {required this.color, this.shineColor = BrandColors.gold});

  final MarkFrame frame;
  final Color color;
  final Color shineColor;

  @override
  void paint(Canvas canvas, Size size) {
    final side = math.min(size.width, size.height);
    if (side <= 0 || frame.opacity <= 0) return;
    final g = _MarkGeometry.instance;
    final dx = (size.width - side) / 2, dy = (size.height - side) / 2;
    final bounds = Offset(dx, dy) & Size(side, side);

    canvas.saveLayer(
      bounds.inflate(side * 0.1),
      Paint()..color = Color.fromRGBO(0, 0, 0, frame.opacity.clamp(0.0, 1.0)),
    );
    final fill = Paint()
      ..color = color
      ..isAntiAlias = true;

    // Each page turns about the spine, toward the viewer, as a book does. Seen face on at
    // 0 degrees (the logo) and nearly edge on when shut.
    final angle = (1 - frame.open.clamp(0.0, 1.0)) * 1.45;
    for (final side0 in const [-1.0, 1.0]) {
      canvas.save();
      final spineX = dx + side * 0.5;
      canvas.clipRect(side0 < 0
          ? Rect.fromLTRB(bounds.left - side, bounds.top - side, spineX, bounds.bottom + side)
          : Rect.fromLTRB(spineX, bounds.top - side, bounds.right + side, bounds.bottom + side));
      // Perspective and turn about the spine itself: translate there, project, turn, and
      // translate back. Setting the perspective entry after the translation projected
      // toward the canvas corner instead, which pushed the opening book to the right.
      final turn = Matrix4.identity()
        ..setEntry(3, 2, 1 / (side * 2.2))
        ..rotateY(side0 * angle);
      final m = Matrix4.translationValues(spineX, dy + side * 0.5, 0)
        ..multiply(turn)
        ..multiply(Matrix4.translationValues(-spineX, -(dy + side * 0.5), 0));
      canvas.transform(m.storage);
      canvas.translate(dx, dy);
      canvas.scale(side);
      canvas.drawPath(g.pages, fill);
      for (var i = 0; i < g.pieces.length; i++) {
        final k = i < frame.pieces.length ? frame.pieces[i] : 1.0;
        if (k <= 0) continue;
        final c = g.centres[i];
        canvas.save();
        canvas.translate(c.dx, c.dy);
        canvas.scale(k);
        canvas.translate(-c.dx, -c.dy);
        canvas.drawPath(g.pieces[i], fill);
        canvas.restore();
      }
      canvas.restore();
    }

    // A band of gold crossing the whole mark, on its pixels only.
    if (frame.shine >= 0 && frame.shine <= 1) {
      final x = bounds.left - side * 0.5 + frame.shine * side * 2;
      canvas.drawRect(
        bounds.inflate(side * 0.1),
        Paint()
          ..blendMode = BlendMode.srcATop
          ..shader = ui.Gradient.linear(
            Offset(x - side * 0.35, bounds.top),
            Offset(x + side * 0.05, bounds.bottom),
            [shineColor.withValues(alpha: 0), shineColor.withValues(alpha: 0.9), shineColor.withValues(alpha: 0)],
            const [0, 0.5, 1],
          ),
      );
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(BrandMarkPainter old) =>
      old.frame != frame || old.color != color || old.shineColor != shineColor;
}

/// The default loader colour for a surface: the brand blue on light, white on dark.
Color brandLoaderColor(BuildContext context) =>
    Theme.of(context).brightness == Brightness.dark ? Colors.white : BrandColors.accent;

/// The loading sign. Fills its box up to [size].
class BrandLoader extends StatefulWidget {
  const BrandLoader({super.key, this.size = 44, this.color, this.from = 0});

  /// Largest side; a smaller box around it wins.
  final double size;

  /// Defaults to [brandLoaderColor].
  final Color? color;

  /// Where in the cycle to start, 0..1 ([kMarkWholeAt] starts from the finished logo).
  final double from;

  @override
  State<BrandLoader> createState() => _BrandLoaderState();
}

class _BrandLoaderState extends State<BrandLoader> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 2200),
  );

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (MediaQuery.disableAnimationsOf(context)) {
      _c.stop();
    } else if (!_c.isAnimating) {
      _c.value = widget.from;
      _c.repeat();
    }
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final color = widget.color ?? brandLoaderColor(context);
    final still = MediaQuery.disableAnimationsOf(context);
    return Semantics(
      label: Localizations.of<L10n>(context, L10n)?.commonLoading ?? 'Loading',
      child: LayoutBuilder(builder: (context, box) {
        final side = math.min(
          widget.size,
          math.min(box.maxWidth.isFinite ? box.maxWidth : widget.size,
              box.maxHeight.isFinite ? box.maxHeight : widget.size),
        );
        return Center(
          child: RepaintBoundary(
            child: SizedBox.square(
              dimension: side,
              child: still
                  ? CustomPaint(painter: BrandMarkPainter(MarkFrame.full, color: color))
                  : AnimatedBuilder(
                      animation: _c,
                      builder: (_, _) => CustomPaint(
                        painter: BrandMarkPainter(loaderFrame(_c.value), color: color),
                      ),
                    ),
            ),
          ),
        );
      }),
    );
  }
}

/// The mark standing still, the way it is printed.
class BrandMark extends StatelessWidget {
  const BrandMark({super.key, this.size = 44, this.color = Colors.white});

  final double size;
  final Color color;

  @override
  Widget build(BuildContext context) => SizedBox.square(
        dimension: size,
        child: CustomPaint(painter: BrandMarkPainter(MarkFrame.full, color: color)),
      );
}
