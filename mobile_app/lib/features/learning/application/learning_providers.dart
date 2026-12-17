import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/i18n/locale_controller.dart';
import '../../../core/providers.dart';
import '../../auth/domain/session.dart';
import '../data/learning_dto.dart';
import '../data/learning_repository.dart';

/// Rebuilt on a language change so titles are refetched in the new language, and on a
/// change of account: one person's courses must not be on screen for the next.
final learningRepositoryProvider = Provider<LearningRepository>((ref) {
  ref.watch(languageCodeProvider);
  ref.watch(sessionProvider.select((s) => s is SessionSignedIn ? s.user.id : null));
  return LearningRepository(client: ref.watch(apiClientProvider));
});

final learningSummaryProvider = FutureProvider<LearningSummary>(
  (ref) => ref.watch(learningRepositoryProvider).summary(),
);

final enrollmentsProvider = FutureProvider<List<Enrollment>>(
  (ref) => ref.watch(learningRepositoryProvider).enrollments(),
);

final certificatesProvider = FutureProvider<List<Certificate>>(
  (ref) => ref.watch(learningRepositoryProvider).certificates(),
);

final watchHistoryProvider = FutureProvider<List<WatchedVideo>>(
  (ref) => ref.watch(learningRepositoryProvider).watchHistory(),
);

final courseProgressProvider = FutureProvider.family<CourseProgress, String>(
  (ref, slug) => ref.watch(learningRepositoryProvider).progress(slug),
);

/// Fetched again when the account changes, and after a lesson is closed (player_screen).
final videoProgressProvider = FutureProvider<Map<int, int>>((ref) async {
  final viewer =
      ref.watch(sessionProvider.select((s) => s is SessionSignedIn ? s.user.id : null));
  if (viewer == null) return const {};
  return ref.watch(learningRepositoryProvider).videoProgress();
});
