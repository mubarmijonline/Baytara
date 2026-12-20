// A picture shown whole, in a space it may not fit.
//
// Covers and posters carry their title in the artwork, so cropping one to fill a space cuts
// words off it (owner, 2026-12-17). When the shapes match, or nearly, the picture fills the
// space edge to edge. When they do not, it stays whole and its own blurred colours fill the
// rest. Every cover and poster in the app goes through here.
import 'dart:ui' as ui;

import 'package:flutter/material.dart';

class WholeImage extends StatefulWidget {
  const WholeImage(this.url, {super.key, this.onError});
  final String url;

  /// Drawn instead of a picture that fails to load. Nothing, by default.
  final WidgetBuilder? onError;

  /// How far apart two shapes may be before the edges a crop takes are worth a frame.
  /// 1376x768 artwork in a 16:9 space is 1% off, and a hairline border looks like a fault.
  static const tolerance = 0.04;

  static bool fits(double picture, double space) =>
      (picture / space - 1).abs() <= tolerance;

  @override
  State<WholeImage> createState() => _WholeImageState();
}

class _WholeImageState extends State<WholeImage> {
  ImageStream? _stream;
  late final _listener = ImageStreamListener(
    (info, _) {
      final ratio = info.image.width / info.image.height;
      info.dispose();
      if (mounted && ratio != _ratio) setState(() => _ratio = ratio);
    },
    onError: (_, _) {}, // the Image below shows it
  );
  double? _ratio;

  void _resolve() {
    final stream =
        NetworkImage(widget.url).resolve(createLocalImageConfiguration(context));
    if (stream.key == _stream?.key) return;
    _stream?.removeListener(_listener);
    _stream = stream..addListener(_listener);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _resolve();
  }

  @override
  void didUpdateWidget(WholeImage old) {
    super.didUpdateWidget(old);
    if (old.url != widget.url) {
      _ratio = null;
      _resolve();
    }
  }

  @override
  void dispose() {
    _stream?.removeListener(_listener);
    super.dispose();
  }

  Widget _picture(BoxFit fit) => Image.network(widget.url,
      fit: fit,
      errorBuilder: (context, _, _) =>
          widget.onError?.call(context) ?? const SizedBox.shrink());

  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, box) {
        final ratio = _ratio;
        if (ratio == null || WholeImage.fits(ratio, box.maxWidth / box.maxHeight)) {
          return SizedBox.expand(child: _picture(BoxFit.cover));
        }
        return Stack(fit: StackFit.expand, children: [
          ClipRect(
            child: ImageFiltered(
              imageFilter: ui.ImageFilter.blur(
                  sigmaX: 18, sigmaY: 18, tileMode: TileMode.mirror),
              child: _picture(BoxFit.cover),
            ),
          ),
          _picture(BoxFit.contain),
        ]);
      });
}
