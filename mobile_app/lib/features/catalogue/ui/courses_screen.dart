// The courses list: search, the full filter set, facet counts, and paging.
//
// Facet counts come from the server, which computes each dimension with its own filter
// excluded. That is why ticking one level does not zero the other level counts, and why
// the numbers here are read rather than derived from the loaded page.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:go_router/go_router.dart';

import '../../payments/data/purchase_availability.dart';
import '../../../core/access/access.dart';
import '../../../core/i18n/app_localizations.dart';
import '../../../core/i18n/error_copy.dart';
import '../../../core/network/dio_client.dart';
import '../../../core/theme/tokens.dart';
import '../application/catalogue_providers.dart';
import '../data/catalogue_repository.dart';
import 'widgets/access_badge.dart';
import 'widgets/course_card.dart';
import '../../../core/theme/branded_title.dart';
import '../../../core/design/brand_refresh.dart';
import '../../../core/design/brand_loader.dart';

/// How the courses are laid out. Cards is the original, large-artwork list.
enum CourseView { cards, list, grid }

/// The chosen layout, kept on the device so the page opens the way the viewer left it.
class CourseViewController extends Notifier<CourseView> {
  static const _key = 'courses.view';
  static const _store = FlutterSecureStorage();

  @override
  CourseView build() {
    _restore();
    return CourseView.cards;
  }

  Future<void> _restore() async {
    try {
      final saved = await _store.read(key: _key);
      final view = CourseView.values.where((v) => v.name == saved).firstOrNull;
      if (view != null) state = view;
    } catch (_) {
      // No storage (tests, a locked keystore): the default is fine.
    }
  }

  Future<void> set(CourseView view) async {
    state = view;
    try {
      await _store.write(key: _key, value: view.name);
    } catch (_) {}
  }
}

final courseViewProvider =
    NotifierProvider<CourseViewController, CourseView>(CourseViewController.new);

class CoursesScreen extends ConsumerStatefulWidget {
  const CoursesScreen({super.key});

  @override
  ConsumerState<CoursesScreen> createState() => _CoursesScreenState();
}

class _CoursesScreenState extends ConsumerState<CoursesScreen> {
  final _scroll = ScrollController();
  final _search = TextEditingController();

  @override
  void initState() {
    super.initState();
    _scroll.addListener(() {
      // Paging starts before the user hits the end, so the next page is usually already
      // there by the time they arrive.
      if (_scroll.position.pixels >= _scroll.position.maxScrollExtent - 600) {
        ref.read(coursesProvider.notifier).loadMore();
      }
    });
  }

  @override
  void dispose() {
    _scroll.dispose();
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final state = ref.watch(coursesProvider);
    final controller = ref.read(coursesProvider.notifier);
    final view = ref.watch(courseViewProvider);

    return Scaffold(
      appBar: AppBar(title: BrandedTitle(l.coursesTitle)),
      body: BrandRefresh(
        onRefresh: controller.refresh,
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _search,
                      textInputAction: TextInputAction.search,
                      onSubmitted: (v) =>
                          controller.apply(controller.query.copyWith(search: v)),
                      decoration: InputDecoration(
                        hintText: l.searchHint,
                        prefixIcon: const Icon(Icons.search, size: 20),
                        isDense: true,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  _FilterButton(
                    active: _activeFilters(controller.query),
                    tooltip: l.filters,
                    onTap: () => _openFilters(context),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsetsDirectional.fromSTEB(18, 2, 10, 2),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      !state.loading && state.items.isNotEmpty ? l.resultsCount(state.total) : '',
                      style: const TextStyle(fontSize: 12.5, color: BrandColors.muted2),
                    ),
                  ),
                  _ViewSwitch(
                    value: view,
                    onChanged: (v) => ref.read(courseViewProvider.notifier).set(v),
                  ),
                ],
              ),
            ),
            Expanded(child: _body(state, controller, l, view)),
          ],
        ),
      ),
    );
  }

  Widget _body(ListingState state, CoursesController controller, L10n l, CourseView view) {
    if (state.loading && state.items.isEmpty) {
      return const Center(child: BrandLoader());
    }
    if (state.error != null && state.items.isEmpty) {
      return _ErrorView(
        message: asApiException(state.error!).code.message(l),
        onRetry: controller.refresh,
        retryLabel: l.commonRetry,
      );
    }
    if (state.items.isEmpty) {
      // Two very different situations wearing the same face. With no filters applied an
      // empty list means the catalogue has nothing; with filters it means the filters
      // excluded everything, and the fix is to clear them.
      final q = controller.query;
      final filtered = q.category != null ||
          q.level != null ||
          q.accessType != null ||
          q.duration != null ||
          q.minRating != null ||
          (q.search?.trim().isNotEmpty ?? false);

      return ListView(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(32, 50, 32, 32),
            child: Column(
              children: [
                Icon(filtered ? Icons.filter_alt_off_outlined : Icons.school_outlined,
                    size: 38, color: BrandColors.muted2),
                const SizedBox(height: 16),
                Text(
                  filtered ? l.noResults : l.coursesEmptyCatalogue,
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: BrandColors.muted, height: 1.8),
                ),
                if (filtered) ...[
                  const SizedBox(height: 14),
                  OutlinedButton(
                    onPressed: () => controller.apply(CourseQuery(sort: q.sort)),
                    child: Text(l.filtersClear),
                  ),
                ],
              ],
            ),
          ),
        ],
      );
    }

    void open(int i) => context.push('/courses/${state.items[i].slug}');
    const footerLoader = Padding(
      padding: EdgeInsets.symmetric(vertical: 24),
      child: Center(child: BrandLoader()),
    );

    // One scroll view for all three layouts, so paging and pull to refresh behave the same.
    return CustomScrollView(
      controller: _scroll,
      physics: const AlwaysScrollableScrollPhysics(),
      slivers: [
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 6, 16, 8),
          sliver: switch (view) {
            CourseView.cards => SliverList.builder(
                itemCount: state.items.length,
                itemBuilder: (context, i) =>
                    CourseCard(course: state.items[i], onTap: () => open(i)),
              ),
            CourseView.list => SliverList.builder(
                itemCount: state.items.length,
                itemBuilder: (context, i) =>
                    CourseListTile(course: state.items[i], onTap: () => open(i)),
              ),
            CourseView.grid => SliverLayoutBuilder(
                builder: (context, box) {
                  final width = box.crossAxisExtent;
                  final columns = width >= 900 ? 4 : (width >= 560 ? 3 : 2);
                  final cardWidth = (width - 12 * (columns - 1)) / columns;
                  return SliverGrid.builder(
                    itemCount: state.items.length,
                    gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                      crossAxisCount: columns,
                      mainAxisSpacing: 12,
                      crossAxisSpacing: 12,
                      // Artwork at 16:10 of the real card width, plus room for the text
                      // that grows with the phone's text size, so titles never clip.
                      mainAxisExtent: cardWidth * 10 / 16 +
                          MediaQuery.textScalerOf(context).scale(92),
                    ),
                    itemBuilder: (context, i) =>
                        CourseGridCard(course: state.items[i], onTap: () => open(i)),
                  );
                },
              ),
          },
        ),
        if (state.hasMore) const SliverToBoxAdapter(child: footerLoader),
        const SliverToBoxAdapter(child: SizedBox(height: 16)),
      ],
    );
  }

  static int _activeFilters(CourseQuery q) => [
        q.category,
        q.level,
        q.accessType,
        q.duration,
        q.minRating,
      ].where((v) => v != null).length;

  Future<void> _openFilters(BuildContext context) async {
    final controller = ref.read(coursesProvider.notifier);
    final applied = await showModalBottomSheet<CourseQuery>(
      context: context,
      isScrollControlled: true,
      builder: (_) => _FilterSheet(
        query: controller.query,
        facets: ref.read(coursesProvider).facets,
      ),
    );
    if (applied != null) await controller.apply(applied);
  }
}

class _FilterSheet extends ConsumerStatefulWidget {
  const _FilterSheet({required this.query, required this.facets});

  final CourseQuery query;
  final Map<String, Map<String, int>> facets;

  @override
  ConsumerState<_FilterSheet> createState() => _FilterSheetState();
}

class _FilterSheetState extends ConsumerState<_FilterSheet> {
  late CourseQuery _draft = widget.query;

  static const _levels = ['beginner', 'intermediate', 'advanced', 'breeders'];
  static const _durations = ['short', 'medium', 'long'];
  static const _sorts = [
    'newest',
    'oldest',
    'popular',
    'rating',
    'price_asc',
    'price_desc',
  ];

  String _levelLabel(String v, L10n l) => switch (v) {
        'beginner' => l.levelBeginner,
        'intermediate' => l.levelIntermediate,
        'breeders' => l.levelBreeders,
        _ => l.levelAdvanced,
      };

  String _durationLabel(String v, L10n l) => switch (v) {
        'short' => l.durationShort,
        'medium' => l.durationMedium,
        _ => l.durationLong,
      };

  String _sortLabel(String v, L10n l) => switch (v) {
        'newest' => l.sortNewest,
        'oldest' => l.sortOldest,
        'popular' => l.sortPopular,
        'rating' => l.sortRating,
        'price_asc' => l.sortPriceAsc,
        _ => l.sortPriceDesc,
      };

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final categories = ref.watch(categoriesProvider);
    final levelCounts = widget.facets['level'] ?? const {};
    final accessCounts = widget.facets['access_type'] ?? const {};

    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.75,
      maxChildSize: 0.95,
      builder: (context, scroll) => Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 16, 12, 8),
            child: Row(children: [
              Text(l.filters,
                  style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
              const Spacer(),
              TextButton(
                onPressed: () => setState(() => _draft = CourseQuery(sort: _draft.sort)),
                child: Text(l.filtersClear),
              ),
            ]),
          ),
          Expanded(
            child: ListView(
              controller: scroll,
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
              children: [
                categories.maybeWhen(
                  data: (list) => _Section(
                    title: l.filterCategory,
                    child: Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        for (final c in list)
                          _Choice(
                            label: c.name,
                            selected: _draft.category == c.slug,
                            onTap: () => setState(() => _draft = _draft.category == c.slug
                                ? _draft.copyWith(clearCategory: true)
                                : _draft.copyWith(category: c.slug)),
                          ),
                      ],
                    ),
                  ),
                  orElse: () => const SizedBox.shrink(),
                ),
                _Section(
                  title: l.filterLevel,
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final v in _levels)
                        _Choice(
                          label: _levelLabel(v, l),
                          count: levelCounts[v],
                          selected: _draft.level == v,
                          onTap: () => setState(() => _draft = _draft.level == v
                              ? _draft.copyWith(clearLevel: true)
                              : _draft.copyWith(level: v)),
                        ),
                    ],
                  ),
                ),
                _Section(
                  title: l.filterAccess,
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final tier in AccessTier.values)
                        if (PurchaseAvailability.pricesVisible || !tier.isPaid)
                        _Choice(
                          label: tierLabel(tier, l),
                          count: accessCounts[tier.wire],
                          selected: _draft.accessType == tier.wire,
                          onTap: () => setState(() => _draft = _draft.accessType == tier.wire
                              ? _draft.copyWith(clearAccessType: true)
                              : _draft.copyWith(accessType: tier.wire)),
                        ),
                    ],
                  ),
                ),
                _Section(
                  title: l.filterDuration,
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final v in _durations)
                        _Choice(
                          label: _durationLabel(v, l),
                          selected: _draft.duration == v,
                          onTap: () => setState(() => _draft = _draft.duration == v
                              ? _draft.copyWith(clearDuration: true)
                              : _draft.copyWith(duration: v)),
                        ),
                    ],
                  ),
                ),
                _Section(
                  title: l.filterRating,
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final v in [3.0, 4.0, 4.5])
                        _Choice(
                          label: '${v.toStringAsFixed(v == 4.5 ? 1 : 0)}+',
                          selected: _draft.minRating == v,
                          onTap: () => setState(() => _draft = _draft.minRating == v
                              ? _draft.copyWith(clearMinRating: true)
                              : _draft.copyWith(minRating: v)),
                        ),
                    ],
                  ),
                ),
                _Section(
                  title: l.filterSort,
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final v in _sorts)
                        if (PurchaseAvailability.pricesVisible || !v.startsWith('price'))
                        _Choice(
                          label: _sortLabel(v, l),
                          selected: _draft.sort == v,
                          onTap: () => setState(() => _draft = _draft.copyWith(sort: v)),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
              child: SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: () => Navigator.of(context).pop(_draft),
                  child: Text(l.filtersApply),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section({required this.title, required this.child});
  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title,
                style: const TextStyle(
                    fontSize: 13.5, fontWeight: FontWeight.w800, color: BrandColors.ink)),
            const SizedBox(height: 10),
            child,
          ],
        ),
      );
}

class _Choice extends StatelessWidget {
  const _Choice({
    required this.label,
    required this.selected,
    required this.onTap,
    this.count,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  /// The server's facet count. Null means this dimension has no counts (category,
  /// duration and rating are not facetted), so nothing is shown rather than a zero.
  final int? count;

  @override
  Widget build(BuildContext context) {
    // A count of zero is worth showing rather than hiding: it tells the user the
    // combination is empty *before* they apply it.
    final text = count == null ? label : '$label ($count)';
    return Semantics(
      selected: selected,
      button: true,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(20),
        child: Container(
          constraints: const BoxConstraints(minHeight: 38),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
          decoration: BoxDecoration(
            color: selected ? BrandColors.accentSoft : BrandColors.surfaceMuted,
            border: Border.all(
                color: selected ? BrandColors.accent : BrandColors.line,
                width: selected ? 1.5 : 1),
            borderRadius: BorderRadius.circular(20),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (selected) ...[
                const Icon(Icons.check, size: 14, color: BrandColors.accent),
                const SizedBox(width: 5),
              ],
              Text(
                text,
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
                  color: selected ? BrandColors.accent : BrandColors.ink2,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ErrorView extends StatelessWidget {
  const _ErrorView({
    required this.message,
    required this.onRetry,
    required this.retryLabel,
  });

  final String message;
  final VoidCallback onRetry;
  final String retryLabel;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(message,
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: BrandColors.muted, height: 1.7)),
              const SizedBox(height: 16),
              OutlinedButton(onPressed: onRetry, child: Text(retryLabel)),
            ],
          ),
        ),
      );
}


/// The filters button beside the search field, with a count of filters in force.
class _FilterButton extends StatelessWidget {
  const _FilterButton({required this.active, required this.tooltip, required this.onTap});

  final int active;
  final String tooltip;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Badge(
      isLabelVisible: active > 0,
      label: Text('$active'),
      backgroundColor: BrandColors.gold,
      textColor: BrandColors.ink,
      child: IconButton.filledTonal(
        tooltip: tooltip,
        onPressed: onTap,
        style: IconButton.styleFrom(
          backgroundColor: active > 0 ? BrandColors.accent : BrandColors.accentSoft,
          foregroundColor: active > 0 ? Colors.white : BrandColors.accent,
          minimumSize: const Size(48, 48),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        ),
        icon: const Icon(Icons.tune_rounded),
      ),
    );
  }
}

/// Cards, list or grid. Three icons, the chosen one filled in the brand colour.
class _ViewSwitch extends StatelessWidget {
  const _ViewSwitch({required this.value, required this.onChanged});

  final CourseView value;
  final ValueChanged<CourseView> onChanged;

  @override
  Widget build(BuildContext context) {
    final l = L10n.of(context);
    final items = [
      (CourseView.cards, Icons.view_agenda_outlined, l.viewCards),
      (CourseView.list, Icons.view_list_rounded, l.viewList),
      (CourseView.grid, Icons.grid_view_rounded, l.viewGrid),
    ];
    return Container(
      padding: const EdgeInsets.all(3),
      decoration: BoxDecoration(
        color: BrandColors.surfaceAlt,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: BrandColors.line),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          for (final (v, icon, label) in items)
            Semantics(
              selected: v == value,
              button: true,
              label: label,
              child: Tooltip(
                message: label,
                child: InkWell(
                  borderRadius: BorderRadius.circular(9),
                  onTap: () => onChanged(v),
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 180),
                    width: 44,
                    height: 36,
                    decoration: BoxDecoration(
                      color: v == value ? BrandColors.accent : Colors.transparent,
                      borderRadius: BorderRadius.circular(9),
                    ),
                    child: Icon(icon,
                        size: 20,
                        color: v == value ? Colors.white : BrandColors.muted),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
