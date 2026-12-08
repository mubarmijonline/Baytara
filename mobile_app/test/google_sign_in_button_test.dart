// The Google button follows Google's own design and stays inert while a sign-in is running.
import 'package:baytara/features/auth/ui/google_sign_in_button.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  Widget host(VoidCallback? onPressed) => MaterialApp(
        home: Scaffold(
          body: GoogleSignInButton(label: 'Continue with Google', onPressed: onPressed),
        ),
      );

  testWidgets('shows the G mark and the label, and taps through', (tester) async {
    var taps = 0;
    await tester.pumpWidget(host(() => taps++));
    expect(find.text('Continue with Google'), findsOneWidget);
    final logo = tester.widget<Image>(find.byType(Image));
    expect((logo.image as AssetImage).assetName, 'assets/brand/google_g.png');
    final material = tester.widget<Material>(
        find.descendant(of: find.byType(GoogleSignInButton), matching: find.byType(Material)));
    expect(material.color, Colors.white);
    await tester.tap(find.byType(GoogleSignInButton));
    expect(taps, 1);
  });

  testWidgets('does nothing while busy', (tester) async {
    await tester.pumpWidget(host(null));
    await tester.tap(find.byType(GoogleSignInButton));
    expect(find.byType(Opacity), findsOneWidget);
  });
}
