// A certificate, and its public verification page.
//
// The same screen serves the holder and anyone they send the serial to. The sheet is drawn by
// the server, so what is seen here, downloaded, printed and shared is one picture. The
// attendance certificate of an exam course has no sheet and keeps the plain card.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart' hide TextDirection;
import 'package:url_launcher/url_launcher.dart';

import '../../../core/i18n/app_localizations.dart';
import '../../../core/i18n/error_copy.dart';
import '../../../core/network/dio_client.dart';
import '../../../core/theme/tokens.dart';
import '../application/learning_providers.dart';
import '../data/learning_dto.dart';
import '../../../core/design/brand_loader.dart';
import '../../../core/design/error_state.dart';

final certificateProvider = FutureProvider.family<Certificate, String>(
  (ref, serial) => ref.watch(learningRepositoryProvider).verifyCertificate(serial),
);

class CertificateScreen extends ConsumerWidget {
  const CertificateScreen({super.key, required this.serial});
  final String serial;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final async = ref.watch(certificateProvider(serial));

    return Scaffold(
      appBar: AppBar(title: Text(l.certificatesTitle)),
      body: async.when(
        loading: () => const Center(child: BrandLoader()),
        error: (e, _) => ErrorState(
          message: asApiException(e).code.message(l),
          onRetry: () => ref.invalidate(certificateProvider(serial)),
        ),
        data: (c) => _Certificate(certificate: c),
      ),
    );
  }
}

class _Certificate extends StatelessWidget {
  const _Certificate({required this.certificate});
  final Certificate certificate;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final locale = Localizations.localeOf(context).languageCode;
    final formatter = DateFormat.yMMMMd(locale == 'en' ? 'en_US' : 'ar_EG');

    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        if (certificate.hasSheet) _Sheet(serial: certificate.serial) else
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 30),
          decoration: BoxDecoration(
            gradient: BrandGradients.darkPanel,
            borderRadius: BorderRadius.circular(16),
          ),
          child: Column(
            children: [
              const Icon(Icons.workspace_premium,
                  size: 46, color: BrandColors.gold),
              const SizedBox(height: 14),
              Text(l.certificateVerified,
                  style: const TextStyle(
                      color: BrandColors.gold, fontSize: 12.5,
                      fontWeight: FontWeight.w700)),
              const SizedBox(height: 18),
              Text(certificate.learnerName,
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                      color: Colors.white, fontSize: 21,
                      fontWeight: FontWeight.w800, height: 1.5)),
              const SizedBox(height: 10),
              Text(certificate.courseTitle,
                  textAlign: TextAlign.center,
                  style: TextStyle(
                      color: Colors.white.withValues(alpha: 0.85),
                      fontSize: 14.5, height: 1.7)),
            ],
          ),
        ),
        const SizedBox(height: 22),
        _Row(label: l.certificateHolder, value: certificate.learnerName),
        if (certificate.issuedAt != null)
          _Row(
            label: l.certificateIssued,
            value: formatter.format(certificate.issuedAt!.toLocal()),
          ),
        if (certificate.scorePercent != null)
          _Row(label: l.certificateScore, value: '${certificate.scorePercent}%', monospace: true)
        else if (certificate.hasSheet)
          _Row(label: l.certificateStatus, value: l.certificateStatusDone),
        _Row(label: l.certificateSerial, value: certificate.serial, monospace: true),
        if (certificate.competenciesEn.isNotEmpty || certificate.competenciesAr.isNotEmpty)
          _Skills(certificate: certificate),
        const SizedBox(height: 22),
        // The verification URL is the shareable artefact, not a PDF: anyone can open it and
        // confirm the certificate without an account.
        SelectableText(
          certificate.verifyUrl,
          textDirection: TextDirection.ltr,
          style: const TextStyle(fontSize: 12.5, color: BrandColors.accent),
        ),
      ],
    );
  }
}

/// The certificate itself, in either version, and the way to keep it.
class _Sheet extends StatefulWidget {
  const _Sheet({required this.serial});
  final String serial;

  @override
  State<_Sheet> createState() => _SheetState();
}

class _SheetState extends State<_Sheet> {
  String? _picked;

  Uri _file(String kind, String lang, {bool download = false}) => Uri.parse(
      '$kApiBaseUrl/certificates/${Uri.encodeComponent(widget.serial)}/sheet.$kind'
      '?lang=$lang${download ? '&download=1' : ''}');

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final lang = _picked ?? (Localizations.localeOf(context).languageCode == 'en' ? 'en' : 'ar');

    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      SegmentedButton<String>(
        showSelectedIcon: false,
        style: const ButtonStyle(minimumSize: WidgetStatePropertyAll(Size(0, 48))),
        segments: [
          ButtonSegment(value: 'ar', label: Text(l.certificateArabic)),
          ButtonSegment(value: 'en', label: Text(l.certificateEnglish)),
        ],
        selected: {lang},
        onSelectionChanged: (s) => setState(() => _picked = s.first),
      ),
      const SizedBox(height: 14),
      // Its shape is known before it arrives, so nothing below it jumps.
      AspectRatio(
        aspectRatio: 1240 / 1754,
        child: ClipRRect(
          borderRadius: BorderRadius.circular(8),
          child: Image.network(
            _file('jpg', lang).toString(),
            key: ValueKey(lang),
            fit: BoxFit.contain,
            semanticLabel: l.certificateVerified,
            loadingBuilder: (_, child, progress) =>
                progress == null ? child : const Center(child: BrandLoader()),
            errorBuilder: (_, _, _) => Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Text(l.certificateImageFailed, textAlign: TextAlign.center,
                    style: const TextStyle(color: BrandColors.muted, height: 1.7)),
              ),
            ),
          ),
        ),
      ),
      const SizedBox(height: 14),
      FilledButton.icon(
        onPressed: () => launchUrl(_file('pdf', lang, download: true),
            mode: LaunchMode.externalApplication),
        icon: const Icon(Icons.download_outlined),
        label: Text(l.certificateDownload),
      ),
    ]);
  }
}

/// What the course taught. English first, as on the website: it is what an employer reads.
class _Skills extends StatefulWidget {
  const _Skills({required this.certificate});
  final Certificate certificate;

  @override
  State<_Skills> createState() => _SkillsState();
}

class _SkillsState extends State<_Skills> {
  late bool _english = widget.certificate.competenciesEn.isNotEmpty;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final en = widget.certificate.competenciesEn, ar = widget.certificate.competenciesAr;
    final items = _english ? en : ar;

    return Padding(
      padding: const EdgeInsets.only(top: 18),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(l.certificateSkills,
            style: const TextStyle(
                fontSize: 16, fontWeight: FontWeight.w800, color: BrandColors.ink)),
        if (en.isNotEmpty && ar.isNotEmpty)
          TextButton.icon(
            onPressed: () => setState(() => _english = !_english),
            icon: const Icon(Icons.translate, size: 18),
            label: Text(_english ? l.certificateSkillsArabic : l.certificateSkillsEnglish),
          ),
        const SizedBox(height: 6),
        Directionality(
          textDirection: _english ? TextDirection.ltr : TextDirection.rtl,
          child: Column(children: [
            for (final (i, item) in items.indexed)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  SizedBox(
                    width: 28,
                    child: Text('${i + 1}.',
                        style: const TextStyle(
                            fontWeight: FontWeight.w800, height: 1.6, color: BrandColors.accent)),
                  ),
                  Expanded(child: _skill(item)),
                ]),
              ),
          ]),
        ),
      ]),
    );
  }

  static Widget _skill(String item) {
    final cut = item.indexOf(':');
    final title = cut > 0 ? item.substring(0, cut) : item;
    final rest = cut > 0 ? item.substring(cut + 1).trim() : '';
    return Text.rich(TextSpan(
      style: const TextStyle(fontSize: 14, height: 1.6, color: BrandColors.ink2),
      children: [
        TextSpan(
            text: title,
            style: const TextStyle(fontWeight: FontWeight.w700, color: BrandColors.ink)),
        if (rest.isNotEmpty) TextSpan(text: '\n$rest'),
      ],
    ));
  }
}

class _Row extends StatelessWidget {
  const _Row({required this.label, required this.value, this.monospace = false});
  final String label;
  final String value;
  final bool monospace;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 9),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              width: 110,
              child: Text(label,
                  style: const TextStyle(fontSize: 13, color: BrandColors.muted2)),
            ),
            Expanded(
              child: Text(
                value,
                textDirection: monospace ? TextDirection.ltr : null,
                style: TextStyle(
                  fontSize: 13.5,
                  fontWeight: FontWeight.w600,
                  fontFamily: monospace ? 'monospace' : null,
                ),
              ),
            ),
          ],
        ),
      );
}
