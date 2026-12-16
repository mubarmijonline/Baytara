// What the App Store build may show, in one place.
//
// **Decided 2026-12-16: on iOS, Baytara is a reader app** (App Store Guideline 3.1.3(a)).
// People open the video they bought on the website, plus the free content, and the app
// sells nothing. The rule that comes with it: nothing for sale may appear. So on iOS a paid
// course or video the account does not own is not listed, has no page, and is never
// mentioned, and there are no prices, offers, plans or payment history.
//
// The rule is the platform's, never the viewer's: every account sees the same behaviour,
// and the notes to App Review describe exactly this.
//
// The server does the filtering (`?reader=1`, backend/app/services/reader_catalogue.py).
// The repositories then drop anything paid that it did not vouch for, so a server that
// predates the parameter cannot put a paid course on an iPhone.
import 'package:flutter/foundation.dart';

abstract final class StoreRules {
  static bool get readerMode => defaultTargetPlatform == TargetPlatform.iOS;

  /// Guideline 5.1.1(v): a phone number may be asked for, not required. The server plays
  /// without one; the watermark then carries the name and email.
  static bool get phoneRequired => !readerMode;

  /// Pages that sell, or that line up courses without saying whose they are. No link leads to them on iOS, and the router turns
  /// away anything that tries.
  static const _salesPages = [
    '/pricing', '/bundles', '/paths', '/business', '/account/payments',
  ];

  static bool isHidden(String location) =>
      readerMode &&
      _salesPages.any((p) => location == p || location.startsWith('$p/'));
}
