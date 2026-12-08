// "Continue with Google", drawn the way Google's own branding guidelines draw it, so it
// reads as the familiar button people trust rather than a generic outlined one (client,
// 2026-12-09): white fill, a 1px #747775 outline, the four-colour G at 20dp, #1F1F1F text,
// a pill shape. The G is Google's own mark (assets/brand/google_g.png, 1x/2x/3x).
import 'package:flutter/material.dart';

class GoogleSignInButton extends StatelessWidget {
  const GoogleSignInButton({
    super.key,
    required this.label,
    required this.onPressed,
  });

  final String label;

  /// Null while busy, which greys the button the way Google's disabled state does.
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    final enabled = onPressed != null;
    return Semantics(
      button: true,
      enabled: enabled,
      label: label,
      excludeSemantics: true,
      child: Opacity(
        opacity: enabled ? 1 : 0.38,
        child: Material(
          color: Colors.white,
          shape: const StadiumBorder(
            side: BorderSide(color: Color(0xFF747775)),
          ),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: onPressed,
            child: SizedBox(
              height: 48,
              width: double.infinity,
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Image.asset(
                    'assets/brand/google_g.png',
                    width: 20,
                    height: 20,
                  ),
                  const SizedBox(width: 12),
                  Flexible(
                    child: Text(
                      label,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        color: Color(0xFF1F1F1F),
                        fontSize: 15,
                        fontWeight: FontWeight.w600,
                      ),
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
