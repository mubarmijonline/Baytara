// Library state. Two reads and a fetch -- nothing here accumulates or pages, because the
// shelf is small and the server returns it whole.
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/i18n/locale_controller.dart';
import '../../../core/providers.dart';
import '../data/library_dto.dart';
import '../data/library_repository.dart';

/// Rebuilt on a language change so titles are refetched in the new language.
final libraryRepositoryProvider = Provider<LibraryRepository>((ref) {
  ref.watch(languageCodeProvider);
  return LibraryRepository(client: ref.watch(apiClientProvider));
});

final booksProvider = FutureProvider<List<Book>>(
  (ref) => ref.watch(libraryRepositoryProvider).books(),
);

final bookProvider = FutureProvider.family<Book, String>(
  (ref, slug) => ref.watch(libraryRepositoryProvider).book(slug),
);
