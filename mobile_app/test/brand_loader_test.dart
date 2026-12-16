import 'package:baytara/core/design/brand_loader.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('the loop closes on itself, so repeating it never jumps', () {
    final start = loaderFrame(0), end = loaderFrame(0.9999);
    expect(start.open, closeTo(end.open, 0.01));
    for (var i = 0; i < start.pieces.length; i++) {
      expect(start.pieces[i], closeTo(end.pieces[i], 0.01));
    }
  });

  test('the mark is whole where a loader may start from the finished logo', () {
    final f = loaderFrame(kMarkWholeAt);
    expect(f.open, closeTo(1, 0.001));
    expect(f.pieces.every((p) => (p - 1).abs() < 0.001), isTrue);
  });

  test('a pull opens the book first and completes the face at the end', () {
    expect(pullFrame(0).open, 0);
    expect(pullFrame(0).pieces.every((p) => p == 0), isTrue);
    final done = pullFrame(1);
    expect(done.open, 1);
    expect(done.pieces.every((p) => p == 1), isTrue);
  });

  testWidgets('fits a small box, as on a button', (tester) async {
    await tester.pumpWidget(const Directionality(
      textDirection: TextDirection.ltr,
      child: Center(child: SizedBox.square(dimension: 18, child: BrandLoader())),
    ));
    await tester.pump(const Duration(milliseconds: 500));
    expect(tester.getSize(find.byType(CustomPaint).last), const Size(18, 18));
  });

  testWidgets('stands still when the phone asks for reduced motion', (tester) async {
    await tester.pumpWidget(const MediaQuery(
      data: MediaQueryData(disableAnimations: true),
      child: Directionality(textDirection: TextDirection.ltr, child: BrandLoader()),
    ));
    // Nothing is ticking, so this settles instead of timing out.
    await tester.pumpAndSettle();
    expect(find.byType(BrandLoader), findsOneWidget);
  });
}
