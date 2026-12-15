// The bootstrap screen: restore tokens, ask the server who they belong to, and let the
// guard decide where the app opens.
//
// It is the native splash, drawn again: the same blue, the same white mark at the same size in
// the same place, so nothing jumps when Flutter takes over. The name then fades in under it.
// There is no spinner unless the start is genuinely slow; on a normal phone this screen is up
// for a moment, and a spinner only made that moment look like loading.
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/i18n/locale_controller.dart';
import '../core/theme/tokens.dart';
import '../features/auth/application/auth_controller.dart';

/// The mark's width on the native splash: 120dp of a 288dp canvas (drawable-*/splash.png).
const _markWidth = 120.0;

class SplashScreen extends ConsumerStatefulWidget {
  const SplashScreen({super.key});

  @override
  ConsumerState<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends ConsumerState<SplashScreen>
    with SingleTickerProviderStateMixin {
  late final AnimationController _entrance = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 450),
  )..forward();
  late final CurvedAnimation _fade =
      CurvedAnimation(parent: _entrance, curve: Curves.easeOutCubic);

  Timer? _slowTimer;
  bool _slow = false;

  @override
  void initState() {
    super.initState();
    _slowTimer = Timer(const Duration(seconds: 2), () {
      if (mounted) setState(() => _slow = true);
    });
    // After the first frame: bootstrap moves the session, which moves the router, and a
    // redirect during build is not allowed.
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      final locale = ref.read(localeProvider.notifier);
      final auth = ref.read(authControllerProvider);
      await locale.restored;
      await auth.bootstrap();
    });
  }

  @override
  void dispose() {
    _slowTimer?.cancel();
    _fade.dispose();
    _entrance.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final still = MediaQuery.disableAnimationsOf(context);
    final Animation<double> fade = still ? const AlwaysStoppedAnimation(1) : _fade;

    return Scaffold(
      backgroundColor: BrandColors.accent,
      body: Stack(
        children: [
          Center(
            child: Image.asset('assets/brand/mark_white.png', width: _markWidth),
          ),
          // Placed from the centre down, so it never moves the mark off the native one.
          Align(
            alignment: const Alignment(0, 0.36),
            child: FadeTransition(
              opacity: fade,
              child: Image.asset('assets/brand/lettering_white.png', width: 112),
            ),
          ),
          if (_slow)
            const Align(
              alignment: Alignment(0, 0.72),
              child: SizedBox(
                width: 96,
                child: LinearProgressIndicator(
                  minHeight: 2,
                  color: BrandColors.gold,
                  backgroundColor: Color(0x33FFFFFF),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
