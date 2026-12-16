// The way into the ultrasound calculator (milestone 29), as one card used wherever the
// calculator is offered: Home, and My learning (client, 2026-12-16). Signing in is asked for
// on the way in, by the route guard.
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../core/i18n/app_localizations.dart';
import '../../../core/theme/tokens.dart';

class SonarEntryCard extends StatelessWidget {
  const SonarEntryCard({super.key});

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    return Material(
      color: Colors.transparent,
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: () => context.push('/tools/sonar'),
        child: Ink(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            gradient: BrandGradients.darkPanel,
            borderRadius: BorderRadius.circular(16),
          ),
          child: Row(children: [
            const Icon(Icons.monitor_heart_outlined, color: BrandColors.gold, size: 30),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(l.sonarEntry,
                      style: const TextStyle(
                          color: Colors.white, fontSize: 16, fontWeight: FontWeight.w800)),
                  Text(l.sonarEntrySubtitle,
                      style: const TextStyle(color: Color(0xFFC9D2F2), fontSize: 12.5)),
                ],
              ),
            ),
            Icon(
              Directionality.of(context) == TextDirection.rtl
                  ? Icons.chevron_left
                  : Icons.chevron_right,
              color: Colors.white,
            ),
          ]),
        ),
      ),
    );
  }
}
