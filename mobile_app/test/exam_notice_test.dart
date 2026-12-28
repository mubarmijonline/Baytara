import 'package:baytara/core/i18n/app_localizations.dart';
import 'package:baytara/features/exam/ui/exam_notice.dart';
import 'package:baytara/features/learning/data/learning_dto.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Future<void> show(WidgetTester tester, ProgressSummary? progress, {String lang = 'ar'}) =>
    tester.pumpWidget(MaterialApp(
      locale: Locale(lang),
      localizationsDelegates: L10n.localizationsDelegates,
      supportedLocales: L10n.supportedLocales,
      home: MediaQuery(
        data: const MediaQueryData(size: Size(320, 640), textScaler: TextScaler.linear(1.6)),
        child: Scaffold(
          body: SingleChildScrollView(
            child: Center(
              child: SizedBox(
                width: 300,
                child: ExamNotice(slug: 'bovine', hasCertificate: true, progress: progress),
              ),
            ),
          ),
        ),
      ),
    ));

void main() {
  testWidgets('says what opens the exam and how much is left', (tester) async {
    await show(tester, const ProgressSummary(percent: 15, completedLessons: 2, totalLessons: 13));
    expect(find.textContaining('أكمل مشاهدة جميع محاضرات الدورة'), findsOneWidget);
    expect(find.text('أنهيت 2 من 13 (15%)'), findsOneWidget);
    expect(find.text('المتبقي: 11'), findsOneWidget);
    expect(find.byType(FilledButton), findsNothing);
    expect(tester.takeException(), isNull); // no overflow on a narrow phone with large text
  });

  testWidgets('becomes the way in once every lecture is watched', (tester) async {
    await show(tester, const ProgressSummary(percent: 100, completedLessons: 13, totalLessons: 13),
        lang: 'en');
    expect(find.text('The final exam is open'), findsOneWidget);
    expect(find.byType(FilledButton), findsOneWidget);
    expect(find.byType(LinearProgressIndicator), findsNothing);
  });

  testWidgets('shows no progress to someone not enrolled', (tester) async {
    await show(tester, null, lang: 'en');
    expect(find.text('Final exam'), findsOneWidget);
    expect(find.byType(LinearProgressIndicator), findsNothing);
  });
}
