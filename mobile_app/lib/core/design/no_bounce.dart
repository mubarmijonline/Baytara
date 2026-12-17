// How every page in the app scrolls: it stops at its ends.
//
// iOS pages bounce by default, and here that opened a white gap above whatever is at the
// top, under a navy bar (owner, 2026-12-17). Android never did. Pull to refresh still works:
// BrandRefresh reads the pull itself on both.
import 'package:flutter/material.dart';

class NoBounce extends MaterialScrollBehavior {
  const NoBounce();

  @override
  ScrollPhysics getScrollPhysics(BuildContext context) => const ClampingScrollPhysics();
}
