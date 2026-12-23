// حاسبة قياسات السونار التناسلي (milestone 29): the website's /tools/sonar, in the app.
//
// Signed in only: the route is not public, so the guard sends a visitor to sign in first.
// The server computes and saves; this screen collects measurements and shows the result,
// the per-measurement estimates, and the account's history. Laid out as on the website
// since milestone 48: species, measurements, case details, with the button always in reach.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart' show DateFormat;
import 'package:share_plus/share_plus.dart';

import '../../../core/design/brand_loader.dart';
import '../../../core/design/error_state.dart';
import '../../../core/i18n/app_localizations.dart';
import '../../../core/i18n/error_copy.dart';
import '../../../core/network/api_error.dart';
import '../../../core/theme/tokens.dart';
import '../application/sonar_providers.dart';
import '../data/sonar_repository.dart';

const _danger = Color(0xFFB3261E);
const _onDark = Color(0xFFD5DCF6);

String speciesName(L10n l, String s) => switch (s) {
  'bovine' => l.sonarSpeciesBovine,
  'buffalo' => l.sonarSpeciesBuffalo,
  'equine' => l.sonarSpeciesEquine,
  'camelid' => l.sonarSpeciesCamelid,
  'ovine' => l.sonarSpeciesOvine,
  'caprine' => l.sonarSpeciesCaprine,
  'canine_small' => l.sonarSpeciesCanineSmall,
  'canine_large' => l.sonarSpeciesCanineLarge,
  'feline' => l.sonarSpeciesFeline,
  // A species the server learns after this build: its code, never another animal's name.
  _ => s,
};

String? _speciesNote(L10n l, String s) => switch (s) {
  'canine_small' => l.sonarSpeciesCanineSmallNote,
  'canine_large' => l.sonarSpeciesCanineLargeNote,
  _ => null,
};

/// Name and abbreviation. Some measurements go by another name in horses, camels, dogs and
/// cats, as in the client's file.
(String, String) measureParts(L10n l, String species, String m) {
  final small = sonarSmallAnimals.contains(species);
  return switch (m) {
    'vesicle' when species == 'equine' => (l.sonarMeasureEquineVesicle, 'EV'),
    'vesicle' when species == 'camelid' => (
      l.sonarMeasureCamelidVesicle,
      'GSD',
    ),
    'vesicle' when small => (l.sonarMeasureSmallVesicle, 'ICC'),
    'vesicle' => (l.sonarMeasureVesicle, 'GSD'),
    'eye_orbit' => (l.sonarMeasureEye, 'Eye'),
    'crl' => (l.sonarMeasureCrl, 'CRL'),
    'bpd' => (l.sonarMeasureBpd, 'BPD'),
    'hl' => (l.sonarMeasureHl, 'HL'),
    'trunk' when species == 'equine' => (l.sonarMeasureAbdomen, 'ABD'),
    'trunk' when species == 'camelid' => (l.sonarMeasureAbdomen, 'TD'),
    'trunk' when small => (l.sonarMeasureSmallTrunk, 'BD'),
    'trunk' => (l.sonarMeasureTrunk, 'Trunk'),
    _ => (l.sonarMeasurePlacentome, 'Placentomes'),
  };
}

/// CRL for the abbreviations a vet writes, the name for the rest.
String _measureShort(L10n l, String species, String m) {
  final (name, code) = measureParts(l, species, m);
  return code == code.toUpperCase() ? code : name;
}

/// Western digits in Arabic too: the ages and millimetres beside these dates use them.
String _date(BuildContext context, DateTime d) {
  final format = DateFormat.yMMMd(Localizations.localeOf(context).languageCode)
    ..useNativeDigits = false;
  return format.format(d);
}

String _birth(BuildContext context, L10n l, SonarExam e) =>
    e.atTerm || e.expectedBirth == null
    ? l.sonarAtTerm
    : _date(context, e.expectedBirth!);

String _mm(double v) =>
    v == v.roundToDouble() ? v.toInt().toString() : v.toString();

/// Months for the large animals, weeks for dogs and cats, as the client's file shows.
String _ageLine(L10n l, SonarExam e) {
  if (e.inWeeks) {
    return e.weekDays > 0
        ? l.sonarWeeksDays(e.weeks, e.weekDays)
        : l.sonarWeeks(e.weeks);
  }
  return e.months == 0
      ? l.sonarUnderMonth
      : l.sonarMonthsDays(e.months, e.extraDays);
}

/// The layout of the client's V7.2 report, as on the website: one numbered block per case,
/// with its measurements. The asterisks are WhatsApp's bold.
String sonarReport(BuildContext context, L10n l, List<SonarExam> exams) {
  final cases = [
    for (final (i, e) in exams.indexed)
      [
        '${i + 1}. *${l.sonarReportCase} (${e.label ?? l.sonarNoLabel})* [${speciesName(l, e.species)}]',
        '   - ${l.sonarReportMeasures}: ${[for (final m in e.perMeasure) '${_measureShort(l, e.species, m.measure)}: ${_mm(m.mm)}mm'].join(' | ')}',
        '   - ${l.sonarReportAge}: ${l.sonarDays(e.ageDays)} (${_ageLine(l, e)})',
        '   - ${l.sonarReportBirth}: ${_birth(context, l, e)}',
      ].join('\n'),
  ];
  return '*${l.sonarReportTitle}:*\n\n${cases.join('\n\n')}';
}

void _share(BuildContext context, L10n l, List<SonarExam> exams) =>
    SharePlus.instance.share(
      ShareParams(text: sonarReport(context, l, exams)),
    );

class SonarScreen extends ConsumerStatefulWidget {
  const SonarScreen({super.key});

  @override
  ConsumerState<SonarScreen> createState() => _SonarScreenState();
}

class _SonarScreenState extends ConsumerState<SonarScreen> {
  String _species = 'bovine';
  final _label = TextEditingController();
  // The result is drawn at the top of the list; after a calculation the list goes back up
  // to show it (client, 2026-10-28).
  final _scroll = ScrollController();
  final _formKey = GlobalKey();
  final _fields = {for (final m in sonarMeasures) m: TextEditingController()};
  final _focus = {for (final m in sonarMeasures) m: FocusNode()};
  DateTime _examDate = DateTime.now();
  bool _busy = false;
  String? _error;

  /// What is wrong with one measurement, shown under its own field.
  Map<String, String> _bad = {};
  SonarExam? _latest;

  @override
  void dispose() {
    _label.dispose();
    _scroll.dispose();
    for (final c in _fields.values) {
      c.dispose();
    }
    for (final f in _focus.values) {
      f.dispose();
    }
    super.dispose();
  }

  List<String> get _visibleMeasures => [
    for (final m in sonarMeasures)
      if (sonarUsesMeasure(_species, m)) m,
  ];

  void _showBad(Map<String, String> bad) {
    setState(() => _bad = bad);
    final first = _visibleMeasures.where(bad.containsKey).firstOrNull;
    if (first != null) _focus[first]!.requestFocus();
  }

  Future<void> _calculate() async {
    final l = L10n.of(context);
    final measures = <String, double>{};
    final bad = <String, String>{};
    for (final m in _visibleMeasures) {
      final v = parseMm(_fields[m]!.text);
      // Empty and zero both mean "not measured".
      if (v == null || v == 0) continue;
      if (v.isNaN) {
        bad[m] = l.sonarErrNumber;
      } else if (v < 0 || v > sonarMaxMm) {
        bad[m] = l.sonarErrRange;
      } else {
        measures[m] = v;
      }
    }
    setState(() => _error = null);
    _showBad(bad);
    if (bad.isNotEmpty) return;
    if (measures.isEmpty) {
      setState(() => _error = l.sonarErrNoMeasurements);
      return;
    }
    FocusScope.of(context).unfocus();
    setState(() => _busy = true);
    try {
      final exam = await ref
          .read(sonarRepositoryProvider)
          .calculate(
            species: _species,
            measures: measures,
            label: _label.text.trim().isEmpty ? null : _label.text.trim(),
            examDate: _examDate,
          );
      for (final c in _fields.values) {
        c.clear();
      }
      _label.clear();
      ref.invalidate(sonarHistoryProvider);
      if (mounted) {
        setState(() => _latest = exam);
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (_scroll.hasClients) {
            _scroll.animateTo(
              0,
              duration: const Duration(milliseconds: 350),
              curve: Curves.easeOut,
            );
          }
        });
      }
    } on ApiException catch (e) {
      if (!mounted) return;
      final field = e.data?['field'];
      final message = switch (e.data?['error']) {
        'out_of_range' => l.sonarErrRange,
        'bad_number' => l.sonarErrNumber,
        'bad_date' => l.sonarErrDate,
        'no_measurements' => l.sonarErrNoMeasurements,
        _ => e.code.message(l),
      };
      if (_visibleMeasures.contains(field)) {
        _showBad({field as String: message});
      } else {
        setState(() => _error = message);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _pickDate() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _examDate,
      firstDate: now.subtract(const Duration(days: 365)),
      lastDate: now,
    );
    if (picked != null) {
      setState(() {
        _examDate = picked;
        _error = null;
      });
    }
  }

  Future<bool> _confirm(String question, String action) async {
    final l = L10n.of(context);
    return await showDialog<bool>(
          context: context,
          builder: (c) => AlertDialog(
            content: Text(question),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(c, false),
                child: Text(l.commonCancel),
              ),
              TextButton(
                onPressed: () => Navigator.pop(c, true),
                child: Text(action, style: const TextStyle(color: _danger)),
              ),
            ],
          ),
        ) ??
        false;
  }

  /// Runs a delete and says so when it did not happen, instead of failing silently.
  Future<bool> _deleting(Future<void> Function() call) async {
    final l = L10n.of(context);
    final messenger = ScaffoldMessenger.of(context);
    try {
      await call();
      ref.invalidate(sonarHistoryProvider);
      return true;
    } on ApiException catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(e.code.message(l))));
      return false;
    }
  }

  Future<void> _clearAll() async {
    final l = L10n.of(context);
    if (!await _confirm(l.sonarClearConfirm, l.sonarClear)) return;
    final done = await _deleting(ref.read(sonarRepositoryProvider).clear);
    if (done && mounted) setState(() => _latest = null);
  }

  Future<void> _deleteOne(SonarExam e) async {
    final l = L10n.of(context);
    final question = l.sonarDeleteConfirm(e.label ?? l.sonarNoLabel);
    if (!await _confirm(question, l.sonarDelete)) return;
    await _deleting(() => ref.read(sonarRepositoryProvider).delete(e.id));
  }

  void _newCase() {
    final form = _formKey.currentContext;
    if (form != null) {
      Scrollable.ensureVisible(
        form,
        duration: const Duration(milliseconds: 350),
        curve: Curves.easeOut,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    return Scaffold(
      backgroundColor: BrandColors.surfaceAlt,
      appBar: AppBar(title: Text(l.sonarEntry)),
      // The button sits under the list, not in it, so it stays above the keyboard while the
      // measurements are typed.
      body: Column(
        children: [
          Expanded(
            // Not a ListView: "new case" scrolls to the form, which a lazy list may not
            // have built yet when the result above it is tall.
            child: SingleChildScrollView(
              controller: _scroll,
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_latest != null) ...[
                    SonarResultPanel(
                      exam: _latest!,
                      onShare: () => _share(context, l, [_latest!]),
                      onNew: _newCase,
                    ),
                    const SizedBox(height: 16),
                  ],
                  _card(
                    key: _formKey,
                    title: _stepTitle(1, l.sonarStepSpecies),
                    child: _speciesGrid(l),
                  ),
                  const SizedBox(height: 12),
                  _card(
                    title: _stepTitle(
                      2,
                      l.sonarStepMeasures,
                      trailing: _enteredCount(l),
                    ),
                    child: _measureFields(l),
                  ),
                  const SizedBox(height: 12),
                  _card(
                    title: _stepTitle(3, l.sonarStepCase),
                    child: _caseDetails(l),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    l.sonarDisclaimer,
                    style: const TextStyle(
                      fontSize: 13,
                      height: 1.6,
                      color: BrandColors.muted,
                    ),
                  ),
                  const SizedBox(height: 24),
                  ..._history(l),
                ],
              ),
            ),
          ),
          _submitBar(l),
        ],
      ),
    );
  }

  Widget _enteredCount(L10n l) => ListenableBuilder(
    listenable: Listenable.merge(_fields.values.toList()),
    builder: (_, _) {
      final visible = _visibleMeasures;
      final n = visible.where((m) => (parseMm(_fields[m]!.text) ?? 0) > 0);
      return Text(
        l.sonarEntered(n.length, visible.length),
        style: const TextStyle(
          fontSize: 13,
          fontWeight: FontWeight.w700,
          color: BrandColors.muted,
        ),
      );
    },
  );

  Widget _speciesGrid(L10n l) => Column(
    children: [
      for (var row = 0; row < sonarSpecies.length; row += 3)
        Padding(
          padding: EdgeInsets.only(top: row == 0 ? 0 : 8),
          child: IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                for (final (i, s)
                    in sonarSpecies.skip(row).take(3).indexed) ...[
                  if (i > 0) const SizedBox(width: 8),
                  Expanded(
                    child: _SpeciesTile(
                      name: speciesName(l, s),
                      note: _speciesNote(l, s),
                      selected: _species == s,
                      onTap: () => setState(() {
                        _species = s;
                        _error = null;
                        _bad = {};
                      }),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
    ],
  );

  Widget _measureFields(L10n l) {
    final visible = _visibleMeasures;
    const sac = ['vesicle', 'placentome'];
    // Horses and camels have no placentomes, so their group is the vesicle alone; dogs and
    // cats are measured on the inner chorionic cavity.
    final sacTitle = sonarSmallAnimals.contains(_species)
        ? l.sonarGroupSmallSac
        : sonarHasPlacentomes(_species)
        ? l.sonarGroupSac
        : l.sonarGroupVesicle;
    final first = [
      for (final m in sac)
        if (visible.contains(m)) m,
    ];
    final fetus = [
      for (final m in visible)
        if (!sac.contains(m)) m,
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          l.sonarHint,
          style: const TextStyle(
            fontSize: 14,
            height: 1.6,
            color: BrandColors.muted,
          ),
        ),
        _groupTitle(sacTitle),
        for (final m in first) _measureRow(l, m, last: false),
        _groupTitle(l.sonarGroupFetus),
        for (final m in fetus) _measureRow(l, m, last: m == fetus.last),
      ],
    );
  }

  Widget _measureRow(L10n l, String m, {required bool last}) {
    final (name, code) = measureParts(l, _species, m);
    final bad = _bad[m];
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 8),
      decoration: const BoxDecoration(
        border: Border(bottom: BorderSide(color: BrandColors.line)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                // The field carries the same words as its own label for a screen reader.
                child: ExcludeSemantics(
                  child: GestureDetector(
                    behavior: HitTestBehavior.opaque,
                    onTap: _focus[m]!.requestFocus,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          name,
                          style: const TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w700,
                            color: BrandColors.ink,
                          ),
                        ),
                        if (!name.toLowerCase().contains(code.toLowerCase()))
                          Text(
                            code,
                            style: const TextStyle(
                              fontSize: 12.5,
                              color: BrandColors.muted2,
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 12),
              SizedBox(
                width: 132,
                child: Semantics(
                  label: '$name $code (mm)',
                  child: Directionality(
                    textDirection: TextDirection.ltr,
                    child: TextField(
                      key: ValueKey('sonar-$m'),
                      controller: _fields[m],
                      focusNode: _focus[m],
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      textInputAction: last
                          ? TextInputAction.done
                          : TextInputAction.next,
                      inputFormatters: [
                        FilteringTextInputFormatter.allow(
                          RegExp('[0-9٠-٩۰-۹.,،٫]'),
                        ),
                        LengthLimitingTextInputFormatter(8),
                      ],
                      // Room for the message under a refused value, above the button.
                      scrollPadding: const EdgeInsets.fromLTRB(20, 20, 20, 90),
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        fontSize: 17,
                        fontWeight: FontWeight.w800,
                        color: BrandColors.ink,
                      ),
                      onChanged: (_) {
                        if (_error != null || _bad.containsKey(m)) {
                          setState(() {
                            _error = null;
                            _bad = {..._bad}..remove(m);
                          });
                        }
                      },
                      decoration: InputDecoration(
                        isDense: true,
                        fillColor: BrandColors.surface,
                        contentPadding: const EdgeInsets.symmetric(
                          vertical: 13,
                          horizontal: 12,
                        ),
                        enabledBorder: _fieldBorder(bad != null),
                        focusedBorder: bad == null ? null : _fieldBorder(true),
                        suffixIconConstraints: const BoxConstraints(),
                        // Always visible, where `suffixText` shows only once focused.
                        suffixIcon: const Padding(
                          padding: EdgeInsets.only(right: 12),
                          child: ExcludeSemantics(
                            child: Text(
                              'mm',
                              style: TextStyle(
                                fontSize: 12.5,
                                color: BrandColors.muted2,
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
          if (bad != null)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: _errorText(bad),
            ),
        ],
      ),
    );
  }

  Widget _caseDetails(L10n l) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      _fieldLabel(l.sonarLabel),
      TextField(
        controller: _label,
        maxLength: 120,
        decoration: InputDecoration(
          hintText: l.sonarLabelHint,
          counterText: '',
          fillColor: BrandColors.surface,
          enabledBorder: _fieldBorder(false),
        ),
      ),
      const SizedBox(height: 12),
      _fieldLabel(l.sonarExamDate),
      OutlinedButton(
        onPressed: _pickDate,
        style: OutlinedButton.styleFrom(
          minimumSize: const Size.fromHeight(50),
          foregroundColor: BrandColors.ink,
          side: const BorderSide(color: _fieldLine, width: 1.5),
          padding: const EdgeInsets.symmetric(horizontal: 12),
        ),
        child: Row(
          children: [
            Expanded(
              child: Text(
                _date(context, _examDate),
                style: const TextStyle(fontSize: 16),
              ),
            ),
            const Icon(Icons.event_outlined, color: BrandColors.accent),
          ],
        ),
      ),
    ],
  );

  Widget _submitBar(L10n l) => Container(
    decoration: const BoxDecoration(
      color: BrandColors.surface,
      border: Border(top: BorderSide(color: BrandColors.line)),
    ),
    child: SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: _errorText(_error!),
              ),
            FilledButton(
              onPressed: _busy ? null : _calculate,
              style: FilledButton.styleFrom(
                minimumSize: const Size.fromHeight(52),
              ),
              child: Text(
                _busy ? l.sonarWorking : l.sonarCalculate,
                style: const TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
          ],
        ),
      ),
    ),
  );

  List<Widget> _history(L10n l) {
    final history = ref.watch(sonarHistoryProvider);
    final all = history.value ?? const <SonarExam>[];
    return [
      Row(
        children: [
          Expanded(
            child: Text(
              l.sonarHistory,
              style: const TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w800,
                color: BrandColors.ink,
              ),
            ),
          ),
          if (all.isNotEmpty) ...[
            IconButton(
              tooltip: l.sonarShare,
              icon: const Icon(Icons.share_outlined, color: BrandColors.accent),
              onPressed: () => _share(context, l, all.take(20).toList()),
            ),
            IconButton(
              tooltip: l.sonarClear,
              icon: const Icon(Icons.delete_sweep_outlined, color: _danger),
              onPressed: _clearAll,
            ),
          ],
        ],
      ),
      const SizedBox(height: 8),
      history.when(
        loading: () => const Center(
          child: Padding(padding: EdgeInsets.all(20), child: BrandLoader()),
        ),
        error: (e, _) => ErrorState(
          message: e is ApiException ? e.code.message(l) : l.errUnknown,
          onRetry: () => ref.invalidate(sonarHistoryProvider),
          compact: true,
        ),
        data: (exams) => exams.isEmpty
            ? _card(
                child: Center(
                  child: Text(
                    l.sonarNoHistory,
                    style: const TextStyle(color: BrandColors.muted),
                  ),
                ),
              )
            : Column(
                children: [
                  for (final e in exams)
                    if (e.id != _latest?.id)
                      Padding(
                        key: ValueKey(e.id),
                        padding: const EdgeInsets.only(bottom: 8),
                        child: SonarCaseRow(
                          exam: e,
                          onShare: () => _share(context, l, [e]),
                          onDelete: () => _deleteOne(e),
                        ),
                      ),
                ],
              ),
      ),
    ];
  }
}

const _fieldLine = Color(0xFFC9CEDE);

OutlineInputBorder _fieldBorder(bool bad) => OutlineInputBorder(
  borderRadius: BorderRadius.circular(12),
  borderSide: BorderSide(color: bad ? _danger : _fieldLine, width: 1.5),
);

Widget _errorText(String text) => Semantics(
  liveRegion: true,
  child: Text(
    text,
    style: const TextStyle(
      color: _danger,
      fontSize: 13.5,
      fontWeight: FontWeight.w700,
    ),
  ),
);

Widget _fieldLabel(String text) => Padding(
  padding: const EdgeInsets.only(bottom: 6),
  child: Text(
    text,
    style: const TextStyle(
      fontSize: 13.5,
      fontWeight: FontWeight.w700,
      color: BrandColors.ink2,
    ),
  ),
);

Widget _groupTitle(String text) => Padding(
  padding: const EdgeInsets.only(top: 14, bottom: 2),
  child: Text(
    text,
    style: const TextStyle(
      fontSize: 13.5,
      fontWeight: FontWeight.w800,
      color: BrandColors.accent,
    ),
  ),
);

Widget _stepTitle(int n, String text, {Widget? trailing}) => Row(
  children: [
    ExcludeSemantics(
      child: Container(
        width: 28,
        height: 28,
        alignment: Alignment.center,
        decoration: const BoxDecoration(
          color: BrandColors.accentSoft,
          shape: BoxShape.circle,
        ),
        child: Text(
          '$n',
          style: const TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w800,
            color: BrandColors.accent,
          ),
        ),
      ),
    ),
    const SizedBox(width: 10),
    Expanded(
      child: Text(
        text,
        style: const TextStyle(
          fontSize: 17,
          fontWeight: FontWeight.w800,
          color: BrandColors.ink,
        ),
      ),
    ),
    ?trailing,
  ],
);

Widget _card({Key? key, Widget? title, required Widget child}) => Container(
  key: key,
  padding: const EdgeInsets.all(16),
  decoration: BoxDecoration(
    color: BrandColors.surface,
    borderRadius: BorderRadius.circular(16),
    border: Border.all(color: BrandColors.line),
  ),
  child: Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      if (title != null) ...[title, const SizedBox(height: 14)],
      child,
    ],
  ),
);

class _SpeciesTile extends StatelessWidget {
  const _SpeciesTile({
    required this.name,
    required this.note,
    required this.selected,
    required this.onTap,
  });

  final String name;
  final String? note;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Semantics(
    inMutuallyExclusiveGroup: true,
    checked: selected,
    child: Material(
      color: selected ? BrandColors.accent : BrandColors.surfaceMuted,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(
          color: selected ? BrandColors.accent : const Color(0xFFDFE3EE),
          width: 1.5,
        ),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: 54),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 6),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(
                  name,
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 14.5,
                    height: 1.3,
                    fontWeight: FontWeight.w700,
                    color: selected ? Colors.white : BrandColors.ink,
                  ),
                ),
                if (note != null)
                  Text(
                    note!,
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      fontSize: 12,
                      color: selected ? Colors.white : BrandColors.muted,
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

/// What each measurement said on its own, so a vet sees whether they agree.
class _MeasureList extends StatelessWidget {
  const _MeasureList({required this.exam});

  final SonarExam exam;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final range = exam.rangeDays;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final (i, m) in exam.perMeasure.indexed)
          Container(
            padding: const EdgeInsets.symmetric(vertical: 9),
            decoration: BoxDecoration(
              border: i == 0
                  ? null
                  : const Border(top: BorderSide(color: BrandColors.line)),
            ),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    measureParts(l, exam.species, m.measure).$1,
                    style: const TextStyle(
                      fontSize: 14,
                      color: BrandColors.ink2,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                Text(
                  '${_mm(m.mm)} mm',
                  textDirection: TextDirection.ltr,
                  style: const TextStyle(
                    fontSize: 14,
                    color: BrandColors.muted,
                  ),
                ),
                SizedBox(
                  width: 92,
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.end,
                    children: [
                      if (m.beyondTerm)
                        const Padding(
                          padding: EdgeInsetsDirectional.only(end: 4),
                          child: Icon(
                            Icons.warning_amber_rounded,
                            size: 16,
                            color: _danger,
                          ),
                        ),
                      Flexible(
                        child: Text(
                          l.sonarDays(m.ageDays),
                          textAlign: TextAlign.end,
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w800,
                            color: m.beyondTerm ? _danger : BrandColors.ink,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        if (exam.perMeasure.length > 1 && range != null)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(
              l.sonarRange(range.$1, range.$2),
              style: const TextStyle(fontSize: 13.5, color: BrandColors.muted),
            ),
          ),
        if (exam.perMeasure.any((m) => m.beyondTerm))
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(
              l.sonarBeyond,
              style: const TextStyle(
                color: _danger,
                fontSize: 13.5,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
      ],
    );
  }
}

Widget _pill(String text, {bool dark = false}) => Container(
  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
  decoration: BoxDecoration(
    color: dark ? const Color(0x2EE9BE43) : BrandColors.accentSoft,
    borderRadius: BorderRadius.circular(99),
  ),
  child: Text(
    text,
    style: TextStyle(
      color: dark ? BrandColors.gold : BrandColors.accent,
      fontSize: 12,
      fontWeight: FontWeight.w800,
    ),
  ),
);

/// The answer just calculated: the age, then the date, then what each measurement said.
class SonarResultPanel extends StatelessWidget {
  const SonarResultPanel({
    super.key,
    required this.exam,
    required this.onShare,
    required this.onNew,
  });

  final SonarExam exam;
  final VoidCallback onShare;
  final VoidCallback onNew;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final e = exam;
    final conception = DateTime(
      e.examDate.year,
      e.examDate.month,
      e.examDate.day - e.ageDays,
    );
    const small = TextStyle(color: _onDark, fontSize: 12.5);
    const strong = TextStyle(
      color: Colors.white,
      fontSize: 14,
      fontWeight: FontWeight.w700,
    );
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        gradient: BrandGradients.darkPanel,
        borderRadius: BorderRadius.circular(18),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              _pill(speciesName(l, e.species), dark: true),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  e.label ?? l.sonarNoLabel,
                  style: strong.copyWith(fontSize: 16),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Text(l.sonarAge, style: small.copyWith(fontSize: 14)),
          Wrap(
            spacing: 10,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(
                l.sonarDays(e.ageDays),
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 36,
                  height: 1.3,
                  fontWeight: FontWeight.w900,
                ),
              ),
              Text(
                _ageLine(l, e),
                style: const TextStyle(
                  color: BrandColors.gold,
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            decoration: BoxDecoration(
              color: BrandColors.gold,
              borderRadius: BorderRadius.circular(12),
            ),
            child: DefaultTextStyle.merge(
              style: const TextStyle(color: Color(0xFF16255C), fontSize: 13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    l.sonarExpected,
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                  Text(
                    _birth(context, l, e),
                    style: const TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.w900,
                    ),
                  ),
                  if (!e.atTerm)
                    Text(l.sonarRemaining(e.daysRemaining, e.gestationDays)),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),
          ExcludeSemantics(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(99),
              child: LinearProgressIndicator(
                value: (e.ageDays / e.gestationDays).clamp(0, 1).toDouble(),
                minHeight: 8,
                color: BrandColors.gold,
                backgroundColor: const Color(0x2EFFFFFF),
              ),
            ),
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l.sonarConception, style: small),
                    Text(_date(context, conception), style: strong),
                  ],
                ),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(l.sonarExamDay, style: small),
                  Text(_date(context, e.examDate), style: strong),
                ],
              ),
            ],
          ),
          const SizedBox(height: 14),
          Container(
            padding: const EdgeInsets.fromLTRB(14, 4, 14, 12),
            decoration: BoxDecoration(
              color: BrandColors.surface,
              borderRadius: BorderRadius.circular(12),
            ),
            child: _MeasureList(exam: e),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              for (final (i, (icon, text, onPressed)) in [
                (Icons.share_outlined, l.sonarShare, onShare),
                (Icons.add, l.sonarNewCase, onNew),
              ].indexed) ...[
                if (i > 0) const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: onPressed,
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(0, 48),
                      backgroundColor: BrandColors.surface,
                      foregroundColor: BrandColors.ink,
                      padding: const EdgeInsets.symmetric(horizontal: 8),
                    ),
                    icon: Icon(icon, size: 18),
                    label: Text(text),
                  ),
                ),
              ],
            ],
          ),
        ],
      ),
    );
  }
}

/// One saved case: the answer on the closed row, the measurements behind it when opened.
class SonarCaseRow extends StatefulWidget {
  const SonarCaseRow({
    super.key,
    required this.exam,
    required this.onShare,
    required this.onDelete,
  });

  final SonarExam exam;
  final VoidCallback onShare;
  final VoidCallback onDelete;

  @override
  State<SonarCaseRow> createState() => _SonarCaseRowState();
}

class _SonarCaseRowState extends State<SonarCaseRow> {
  bool _open = false;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final e = widget.exam;
    const small = TextStyle(fontSize: 12.5, color: BrandColors.muted);
    const strong = TextStyle(
      fontSize: 15,
      fontWeight: FontWeight.w800,
      color: BrandColors.ink,
    );
    return Material(
      color: BrandColors.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: BrandColors.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            expanded: _open,
            child: InkWell(
              onTap: () => setState(() => _open = !_open),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            e.label ?? l.sonarNoLabel,
                            style: strong,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(l.sonarDays(e.ageDays), style: strong),
                        const SizedBox(width: 6),
                        Icon(
                          _open ? Icons.expand_less : Icons.expand_more,
                          color: BrandColors.muted2,
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Wrap(
                      spacing: 8,
                      runSpacing: 4,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        _pill(speciesName(l, e.species)),
                        Text(_date(context, e.examDate), style: small),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Text.rich(
                      TextSpan(
                        text: '${l.sonarReportBirth}: ',
                        style: small,
                        children: [
                          TextSpan(
                            text: _birth(context, l, e),
                            style: strong.copyWith(fontSize: 14),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
          if (_open)
            Padding(
              padding: const EdgeInsets.fromLTRB(14, 0, 14, 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Divider(height: 1),
                  _MeasureList(exam: e),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    children: [
                      OutlinedButton.icon(
                        onPressed: widget.onShare,
                        icon: const Icon(Icons.share_outlined, size: 18),
                        label: Text(l.sonarShare),
                      ),
                      OutlinedButton.icon(
                        onPressed: widget.onDelete,
                        style: OutlinedButton.styleFrom(
                          foregroundColor: _danger,
                        ),
                        icon: const Icon(Icons.delete_outline, size: 18),
                        label: Text(l.sonarDelete),
                      ),
                    ],
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}
