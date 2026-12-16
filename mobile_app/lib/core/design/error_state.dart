// One way to say "that did not load", everywhere: what went wrong, and a way out.
//
// A failed load used to leave a line of text and nothing to press, so the only recovery was
// leaving the screen. Every load error now carries "Try again" (client, 2026-12-16).
import 'package:flutter/material.dart';

import '../i18n/app_localizations.dart';
import '../theme/tokens.dart';

class ErrorState extends StatelessWidget {
  const ErrorState({
    super.key,
    required this.message,
    required this.onRetry,
    this.compact = false,
    this.onDark = false,
  });

  final String message;

  /// Loads again. Usually `() => ref.invalidate(provider)`.
  final VoidCallback onRetry;

  /// One row for a section inside a page, instead of the full centred block.
  final bool compact;

  /// White text, for dark surfaces.
  final bool onDark;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final text = onDark ? Colors.white : BrandColors.ink2;
    final retry = TextButton.icon(
      onPressed: onRetry,
      icon: const Icon(Icons.refresh_rounded, size: 18),
      label: Text(l.commonRetry),
      style: TextButton.styleFrom(
        foregroundColor: onDark ? BrandColors.gold : BrandColors.accent,
        minimumSize: const Size(48, 44),
        textStyle: const TextStyle(fontWeight: FontWeight.w700),
      ),
    );

    if (compact) {
      return Semantics(
        liveRegion: true,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
          child: Row(
            children: [
              Icon(Icons.cloud_off_rounded, size: 20, color: text.withValues(alpha: 0.7)),
              const SizedBox(width: 10),
              Expanded(
                child: Text(message, style: TextStyle(color: text, fontSize: 14, height: 1.5)),
              ),
              retry,
            ],
          ),
        ),
      );
    }

    return Semantics(
      liveRegion: true,
      child: Center(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 32, vertical: 40),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 64,
                height: 64,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: onDark ? const Color(0x1FFFFFFF) : BrandColors.accentSoft,
                ),
                child: Icon(Icons.cloud_off_rounded,
                    size: 30, color: onDark ? Colors.white70 : BrandColors.accent),
              ),
              const SizedBox(height: 16),
              Text(
                message,
                textAlign: TextAlign.center,
                style: TextStyle(color: text, fontSize: 15, height: 1.7),
              ),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: onRetry,
                icon: const Icon(Icons.refresh_rounded, size: 18),
                label: Text(l.commonRetry),
                style: FilledButton.styleFrom(
                  backgroundColor: onDark ? BrandColors.gold : BrandColors.accent,
                  foregroundColor: onDark ? BrandColors.ink : Colors.white,
                  minimumSize: const Size(140, 48),
                  shape: const StadiumBorder(),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
