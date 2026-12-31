// The certificate in the app (milestone 61): the server's own sheet, the facts, the
// competencies, and the plain card for the one kind that has no sheet.
import 'package:baytara/core/i18n/app_localizations.dart';
import 'package:baytara/features/learning/data/learning_dto.dart';
import 'package:baytara/features/learning/ui/certificate_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

Certificate cert([Map<String, dynamic> extra = const {}]) => Certificate.fromJson({
      'serial': 'BT-1', 'kind': 'achievement', 'learner_name': 'Mina', 'score_percent': 95,
      'issued_at': '2026-12-31T12:00:00+00:00', 'course': {'title': 'Bovine', 'slug': 'b'},
      'competencies': {'en': ['Basics: physics.'], 'ar': ['أساسيات: فيزياء.']},
      ...extra,
    });

Future<void> show(WidgetTester t, Certificate c, {String lang = 'ar', double scale = 1}) async {
  t.view.physicalSize = const Size(360, 3200);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  await t.pumpWidget(ProviderScope(
    overrides: [certificateProvider('BT-1').overrideWith((_) async => c)],
    child: MaterialApp(
      locale: Locale(lang),
      localizationsDelegates: L10n.localizationsDelegates,
      supportedLocales: L10n.supportedLocales,
      builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(scale)), child: child!),
      home: const CertificateScreen(serial: 'BT-1'),
    ),
  ));
  await t.pump();
  await t.pump(const Duration(milliseconds: 50));
}

String sheet(WidgetTester t) =>
    (t.widget<Image>(find.byType(Image).first).image as NetworkImage).url;

void main() {
  testWidgets('shows the sheet in the reader language and turns to the other', (t) async {
    await show(t, cert());
    expect(sheet(t), contains('/certificates/BT-1/sheet.jpg?lang=ar'));
    expect(find.text('95%'), findsOneWidget);
    await t.tap(find.text('النسخة الإنجليزية'));
    await t.pump();
    expect(sheet(t), contains('lang=en'));
  });

  testWidgets('competencies open in English, and turn to Arabic', (t) async {
    await show(t, cert());
    expect(find.textContaining('Basics', findRichText: true), findsOneWidget);
    await t.tap(find.text('عرض باللغة العربية'));
    await t.pump();
    expect(find.textContaining('أساسيات', findRichText: true), findsOneWidget);
    expect(find.textContaining('Basics', findRichText: true), findsNothing);
  });

  testWidgets('without an exam it says the course was completed', (t) async {
    await show(t, cert({'kind': 'certificate', 'score_percent': null, 'competencies': null}));
    expect(find.text('تم إتمام جميع المحاضرات (100%)'), findsOneWidget);
    expect(find.text('المهارات الإكلينيكية المكتسبة'), findsNothing);
  });

  testWidgets('the attendance certificate keeps its card and asks for no sheet', (t) async {
    await show(t, cert({'kind': 'completion', 'score_percent': null, 'competencies': null}));
    expect(find.byIcon(Icons.workspace_premium), findsOneWidget);
    expect(find.byType(SegmentedButton<String>), findsNothing);
    expect(find.text('تم إتمام جميع المحاضرات (100%)'), findsNothing);
  });

  for (final (lang, scale) in [('ar', 1.6), ('en', 1.6)]) {
    testWidgets('large text does not overflow ($lang)', (t) async {
      await show(t, cert(), lang: lang, scale: scale);
      expect(t.takeException(), isNull);
    });
  }
}
