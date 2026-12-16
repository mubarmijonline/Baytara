// "Continue with Apple", to Apple's guidelines for a custom button: black, Apple's own logo
// and wording, no smaller than the other ways in, and above them. The same height and shape
// as the Google button beside it. The logo is the system font's own glyph (U+F8FF), which
// only Apple devices have, and only they show this button.
import 'package:flutter/material.dart';

class AppleSignInButton extends StatelessWidget {
  const AppleSignInButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.busy = false,
  });

  final String label;

  /// Null while any sign-in is running.
  final VoidCallback? onPressed;

  /// This button's own sign-in is running: the logo gives way to a spinner.
  final bool busy;

  @override
  Widget build(BuildContext context) {
    final enabled = onPressed != null;
    return Semantics(
      button: true,
      enabled: enabled,
      label: label,
      excludeSemantics: true,
      child: Opacity(
        opacity: enabled || busy ? 1 : 0.38,
        child: Material(
          color: Colors.black,
          shape: const StadiumBorder(),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: onPressed,
            overlayColor: WidgetStatePropertyAll(Colors.white.withValues(alpha: 0.12)),
            child: SizedBox(
              height: 48,
              width: double.infinity,
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  SizedBox.square(
                    dimension: 20,
                    child: busy
                        ? const CircularProgressIndicator(
                            strokeWidth: 2, color: Colors.white)
                        : const Center(
                            child: Text('',
                                textScaler: TextScaler.noScaling,
                                style: TextStyle(
                                    fontFamily: '.SF Pro Text',
                                    fontSize: 19,
                                    height: 1,
                                    color: Colors.white)),
                          ),
                  ),
                  const SizedBox(width: 10),
                  Flexible(
                    child: Text(
                      label,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          fontFamily: '.SF Pro Text',
                          fontFamilyFallback: ['Thmanyah'],
                          fontSize: 16,
                          fontWeight: FontWeight.w500,
                          color: Colors.white),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
