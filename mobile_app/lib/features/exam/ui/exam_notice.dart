// The exam at the end of a course, said before it opens (client, 2026-12-28).
//
// It opens only when every lecture is watched, and nothing on the course page said so: a
// student looking for it found nothing. The same card as the website's: what opens it, how
// far along they are, and the way in once it is open.
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../core/i18n/app_localizations.dart';
import '../../../core/theme/tokens.dart';
import '../../learning/data/learning_dto.dart';

class ExamNotice extends StatelessWidget {
  const ExamNotice({
    super.key,
    required this.slug,
    required this.hasCertificate,
    this.progress,
  });

  final String slug;
  final bool hasCertificate;

  /// Null for someone not enrolled: the card then only says the exam exists.
  final ProgressSummary? progress;

  static const _green = Color(0xFF1A7F4B);

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final p = progress;
    final open = p?.isComplete ?? false;

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: open ? const Color(0xFFE8F4EE) : const Color(0xFFFDF6E3),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: open ? const Color(0xFFB9DFCA) : const Color(0xFFF0DBA0)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          CircleAvatar(
            radius: 19,
            backgroundColor: open ? _green : BrandColors.gold,
            child: Icon(open ? Icons.workspace_premium_rounded : Icons.lock_outline_rounded,
                size: 20, color: open ? Colors.white : BrandColors.ink),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(open ? l.examNoticeOpenTitle : l.examNoticeTitle,
                    style: const TextStyle(
                        fontSize: 15.5, fontWeight: FontWeight.w800, color: BrandColors.ink)),
                const SizedBox(height: 4),
                Text(
                  open
                      ? l.examNoticeOpenBody
                      : hasCertificate
                          ? l.examNoticeBody
                          : l.examNoticeBodyNoCertificate,
                  style: const TextStyle(fontSize: 14, height: 1.8, color: BrandColors.ink2),
                ),
                if (!open && p != null && p.totalLessons > 0) ...[
                  const SizedBox(height: 12),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(8),
                    child: LinearProgressIndicator(
                      value: p.percent / 100,
                      minHeight: 8,
                      color: BrandColors.accent,
                      backgroundColor: const Color(0x1F1E2A5E),
                    ),
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 14,
                    runSpacing: 2,
                    alignment: WrapAlignment.spaceBetween,
                    children: [
                      for (final text in [
                        l.examNoticeDone(p.completedLessons, p.totalLessons, p.percent),
                        l.examNoticeLeft(p.totalLessons - p.completedLessons),
                      ])
                        Text(text,
                            style: const TextStyle(
                                fontSize: 13, fontWeight: FontWeight.w700, color: BrandColors.ink)),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(l.examNoticeHint,
                      style: const TextStyle(fontSize: 12.5, height: 1.7, color: BrandColors.muted)),
                ],
                if (open) ...[
                  const SizedBox(height: 12),
                  FilledButton(
                    onPressed: () => context.push('/courses/$slug/exam'),
                    style: FilledButton.styleFrom(
                        backgroundColor: _green, minimumSize: const Size(140, 48)),
                    child: Text(l.examAction),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}
