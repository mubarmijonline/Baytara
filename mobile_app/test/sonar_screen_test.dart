// The calculator screen (milestone 48): species, measurements, case details, and a result.
import 'package:baytara/core/i18n/app_localizations.dart';
import 'package:baytara/features/tools/application/sonar_providers.dart';
import 'package:baytara/features/tools/data/sonar_repository.dart';
import 'package:baytara/features/tools/ui/sonar_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

SonarExam _exam({
  int id = 9,
  String label = 'camel 12',
  String species = 'camelid',
}) => SonarExam(
  id: id,
  label: label,
  species: species,
  examDate: DateTime(2026, 12, 23),
  ageDays: 98,
  months: 3,
  extraDays: 8,
  gestationDays: 385,
  daysRemaining: 287,
  atTerm: false,
  expectedBirth: DateTime(2027, 10, 6),
  rangeDays: (93, 98),
  perMeasure: const [
    SonarMeasureAge(measure: 'eye_orbit', mm: 10, ageDays: 93, beyondTerm: false),
    SonarMeasureAge(measure: 'bpd', mm: 30, ageDays: 98, beyondTerm: false),
  ],
);

class _FakeRepo implements SonarRepository {
  final sent = <(String, Map<String, double>)>[];
  final deleted = <int>[];

  @override
  Future<SonarExam> calculate({
    required String species,
    required Map<String, double> measures,
    String? label,
    DateTime? examDate,
  }) async {
    sent.add((species, measures));
    return _exam();
  }

  @override
  Future<List<SonarExam>> history() async => [
    if (!deleted.contains(3)) _exam(id: 3, label: 'old case', species: 'bovine'),
  ];

  @override
  Future<void> delete(int id) async => deleted.add(id);

  @override
  Future<void> clear() async {}
}

Future<_FakeRepo> _pump(WidgetTester tester, {String lang = 'en'}) async {
  tester.view.physicalSize = const Size(375, 780);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final repo = _FakeRepo();
  await tester.pumpWidget(
    ProviderScope(
      overrides: [sonarRepositoryProvider.overrideWithValue(repo)],
      child: MaterialApp(
        locale: Locale(lang),
        supportedLocales: const [Locale('ar'), Locale('en')],
        localizationsDelegates: const [
          L10n.delegate,
          GlobalMaterialLocalizations.delegate,
          GlobalWidgetsLocalizations.delegate,
          GlobalCupertinoLocalizations.delegate,
        ],
        home: const SonarScreen(),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return repo;
}

Finder _field(String m) => find.byKey(ValueKey('sonar-$m'));

void main() {
  testWidgets('a camel has no placentomes, and Arabic digits are read', (tester) async {
    final repo = await _pump(tester);
    expect(_field('placentome'), findsOneWidget);
    await tester.tap(find.text('Camels'));
    await tester.pumpAndSettle();
    expect(_field('placentome'), findsNothing);
    expect(find.text('TD'), findsOneWidget);

    await tester.enterText(_field('eye_orbit'), '١٠');
    await tester.enterText(_field('bpd'), '۳۰٫۵');
    await tester.pump();
    expect(find.text('2 of 6'), findsOneWidget);
    // Always on screen, wherever the list is scrolled to.
    await tester.tap(find.text('Calculate and save the case'));
    await tester.pumpAndSettle();

    expect(repo.sent.single.$1, 'camelid');
    expect(repo.sent.single.$2, {'eye_orbit': 10.0, 'bpd': 30.5});
    expect(find.text('98 days'), findsWidgets);
    expect(find.text('Oct 6, 2027'), findsOneWidget);
  });

  testWidgets('an impossible value is refused under its own field', (tester) async {
    final repo = await _pump(tester);
    await tester.tap(find.text('Calculate and save the case'));
    await tester.pumpAndSettle();
    expect(find.text('Enter at least one measurement.'), findsOneWidget);

    await tester.enterText(_field('crl'), '4000');
    await tester.enterText(_field('bpd'), '1.2.3');
    await tester.tap(find.text('Calculate and save the case'));
    await tester.pumpAndSettle();
    expect(find.textContaining('at most 1000 mm'), findsOneWidget);
    expect(find.text('Enter a valid number.'), findsOneWidget);
    expect(repo.sent, isEmpty);
  });

  testWidgets('a saved case opens, and is deleted only after a yes', (tester) async {
    final repo = await _pump(tester);
    await tester.ensureVisible(find.text('old case'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('old case'));
    await tester.pumpAndSettle();
    expect(find.text('10 mm'), findsOneWidget);
    await tester.ensureVisible(find.text('Delete'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Delete'));
    await tester.pumpAndSettle();
    expect(repo.deleted, isEmpty);
    await tester.tap(find.text('Delete').last);
    await tester.pumpAndSettle();
    expect(repo.deleted, [3]);
    expect(find.text('old case'), findsNothing);
  });

  testWidgets('fits a small phone in Arabic with large text', (tester) async {
    tester.platformDispatcher.textScaleFactorTestValue = 1.5;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await _pump(tester, lang: 'ar');
    await tester.tap(find.text('الإبل'));
    await tester.pumpAndSettle();
    await tester.enterText(_field('bpd'), '30');
    await tester.tap(find.text('احسب العمر وسجّل الحالة'));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.text('98 يوم'), findsWidgets);
  });
}
