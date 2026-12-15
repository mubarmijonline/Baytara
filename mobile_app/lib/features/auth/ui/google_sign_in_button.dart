// "Continue with Google", to Google's branding guidelines for the light button, so it reads
// as the button people already know from every other app: white fill, a 1px #747775 outline,
// the four-colour G at 20dp, and the label in Roboto Medium 14/20 #1F1F1F. Roboto is the one
// place the app leaves its own typeface: the label in the brand font is what made the button
// look home-made. The G is Google's own mark (assets/brand/google_g.png, 1x/2x/3x).
//
// Tapping it opens Google's own account chooser; the app draws none of that.
import 'package:flutter/material.dart';

class GoogleSignInButton extends StatelessWidget {
  const GoogleSignInButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.busy = false,
  });

  final String label;

  /// Null while any sign-in is running, which greys the button as Google's disabled state does.
  final VoidCallback? onPressed;

  /// This button's own sign-in is running: the G gives way to a spinner.
  final bool busy;

  static const _ink = Color(0xFF1F1F1F);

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
          color: Colors.white,
          shape: const StadiumBorder(side: BorderSide(color: Color(0xFF747775))),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: onPressed,
            overlayColor: WidgetStatePropertyAll(_ink.withValues(alpha: 0.08)),
            child: SizedBox(
              height: 48,
              width: double.infinity,
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    SizedBox.square(
                      dimension: 20,
                      child: busy
                          ? const CircularProgressIndicator(
                              strokeWidth: 2, color: Color(0xFF4285F4))
                          : Image.asset('assets/brand/google_g.png'),
                    ),
                    const SizedBox(width: 12),
                    Flexible(
                      child: Text(
                        label,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontFamily: 'Roboto',
                          // Roboto has no Arabic.
                          fontFamilyFallback: ['Thmanyah'],
                          fontSize: 14,
                          height: 20 / 14,
                          letterSpacing: 0,
                          fontWeight: FontWeight.w500,
                          color: _ink,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
