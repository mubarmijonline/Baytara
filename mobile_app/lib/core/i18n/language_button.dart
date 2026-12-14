// Switches between Arabic and English in one tap, wherever the user is.
//
// Settings has the same choice, but Settings is behind an account, so a visitor had no way
// to read the app in English (client, 2026-12-14). It names the language it switches *to*,
// in that language's own script: someone who cannot read Arabic has to recognise it.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'app_localizations.dart';
import 'locale_controller.dart';

class LanguageButton extends ConsumerWidget {
  const LanguageButton({super.key, this.color = Colors.white});

  final Color color;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = L10n.of(context);
    final arabic = ref.watch(localeProvider).languageCode == 'ar';
    return TextButton.icon(
      onPressed: () => ref.read(localeProvider.notifier).toggle(),
      style: TextButton.styleFrom(foregroundColor: color),
      icon: const Icon(Icons.language, size: 18),
      label: Text(arabic ? l.settingsEnglish : l.settingsArabic),
    );
  }
}
