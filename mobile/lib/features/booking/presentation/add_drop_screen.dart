import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/dio_client.dart';
import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/utils/gh_phone.dart';
import '../../../shared/widgets/app_text_field.dart';
import '../../../shared/widgets/place_tile.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../domain/entities.dart';
import 'booking_controller.dart';
import 'recipient_quick_fill.dart';
import '../../../core/theme/palette.dart';
import '../../../shared/widgets/error_snack.dart';
import '../../../shared/widgets/search_error.dart';
import '../../../shared/widgets/skeleton.dart';

/// Adds one extra drop-off to a multi-drop order: pick a location, then the
/// recipient and package. Pops back to the drop-offs list on save.
class AddDropScreen extends ConsumerStatefulWidget {
  const AddDropScreen({super.key});

  @override
  ConsumerState<AddDropScreen> createState() => _AddDropScreenState();
}

class _AddDropScreenState extends ConsumerState<AddDropScreen> {
  final _searchCtrl = TextEditingController();
  final _searchFocus = FocusNode();
  final _recipientName = TextEditingController();
  final _recipientPhone = TextEditingController();

  Timer? _debounce;
  bool _resolving = false;
  List<PlaceSuggestion> _results = const [];

  /// The query the on-screen results belong to. Searches are fired off a
  /// debounce and answered out of order, so a slow response for an old query
  /// would otherwise overwrite a newer, better one.
  String _query = '';

  /// The message from the last failed search, cleared by the next one that
  /// succeeds. Null while search is healthy.
  String? _searchError;

  /// Whether the search list is up, as explicit state rather than
  /// `_searchFocus.hasFocus`: on the web, clicking a suggestion blurs the field
  /// on mouse-DOWN, which would unmount the list before the tap lands. Cleared
  /// only by actually picking a place.
  bool _searching = true;

  GeoPlace? _place;
  PackageSize _size = PackageSize.small;

  @override
  void initState() {
    super.initState();
    _searchFocus.addListener(() {
      // Focus only ever turns searching back on (tapping the field again).
      if (mounted && _searchFocus.hasFocus && !_searching) {
        setState(() => _searching = true);
      }
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _searchFocus.requestFocus();
    });
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _searchCtrl.dispose();
    _searchFocus.dispose();
    _recipientName.dispose();
    _recipientPhone.dispose();
    super.dispose();
  }

  bool get _valid =>
      _place != null &&
      _recipientName.text.trim().isNotEmpty &&
      _recipientPhone.text.trim().length >= 9;

  void _onQueryChanged(String query) {
    setState(() {});
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 350), () => _search(query));
  }

  Future<void> _search(String query) async {
    _query = query;
    try {
      final results =
          await ref.read(bookingControllerProvider.notifier).search(query);
      if (!mounted || query != _query) return;
      setState(() {
        _results = results;
        _searchError = null;
      });
    } catch (error) {
      if (!mounted || query != _query) return;
      // Reported in the list rather than a snack: the sender is mid-type, and
      // the failure belongs where the results they're waiting for would be.
      setState(() {
        _results = const [];
        _searchError = asApiException(error).message;
      });
    }
  }

  Future<void> _select(PlaceSuggestion suggestion) async {
    setState(() => _resolving = true);
    try {
      final place = await ref
          .read(deliveryRepositoryProvider)
          .resolve(suggestion.placeId);
      if (!mounted) return;
      setState(() {
        _place = place;
        _searchCtrl.text = place.address;
        _results = const [];
        _searching = false; // location chosen — move on to the recipient form
      });
      FocusScope.of(context).unfocus();
    } catch (error) {
      if (mounted) {
        showErrorSnack(context, error);
      }
    } finally {
      if (mounted) setState(() => _resolving = false);
    }
  }

  void _save() {
    ref.read(bookingControllerProvider.notifier).addDrop(
          DropDraft(
            place: _place!,
            recipientName: _recipientName.text.trim(),
            recipientPhone: ghPhoneToE164(_recipientPhone.text),
            packageSize: _size,
          ),
        );
    context.pop();
  }

  @override
  Widget build(BuildContext context) {
    final searching = _searching && _place == null;

    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 6, 22, 0),
              child: Row(
                children: [
                  const SomaBackButton(),
                  const SizedBox(width: 14),
                  Text('Add drop-off', style: context.text.h3),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 16, 22, 0),
              child: AppTextField(
                controller: _searchCtrl,
                focusNode: _searchFocus,
                hintText: 'Where to?',
                onChanged: _onQueryChanged,
                onTap: () => setState(() => _place = null),
              ),
            ),
            Expanded(
              child: _resolving
                  ? const SkeletonRows(count: 5, leadingSize: 34)
                  : searching
                      ? _buildSearchResults()
                      : _RecipientForm(
                          nameController: _recipientName,
                          phoneController: _recipientPhone,
                          size: _size,
                          onSize: (s) => setState(() => _size = s),
                          onChanged: () => setState(() {}),
                        ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 0, 22, 16),
              child: PrimaryButton(
                label: 'Add drop-off',
                onPressed: _valid ? _save : null,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSearchResults() {
    if (_searchError != null) {
      return Padding(
        padding: const EdgeInsets.fromLTRB(22, 12, 22, 16),
        child: SearchError(
          message: _searchError!,
          onRetry: () => _search(_query),
        ),
      );
    }
    if (_results.isEmpty) return const SizedBox.shrink();
    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(22, 12, 22, 16),
      keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
      itemCount: _results.length,
      separatorBuilder: (_, __) => Divider(
        height: 1,
        color: context.soma.divider,
      ),
      itemBuilder: (_, i) => PlaceTile(
        title: _results[i].title,
        subtitle: _results[i].subtitle,
        onTap: () => _select(_results[i]),
      ),
    );
  }
}

class _RecipientForm extends StatelessWidget {
  const _RecipientForm({
    required this.nameController,
    required this.phoneController,
    required this.size,
    required this.onSize,
    required this.onChanged,
  });

  final TextEditingController nameController;
  final TextEditingController phoneController;
  final PackageSize size;
  final ValueChanged<PackageSize> onSize;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(22, 18, 22, 16),
      children: [
        Text("Who's receiving it?", style: context.text.labelBold),
        const SizedBox(height: 10),
        RecipientQuickFill(
          includeMe: false,
          onFill: (name, phoneDigits) {
            nameController.text = name;
            phoneController.text = phoneDigits;
            onChanged();
          },
        ),
        const SizedBox(height: 10),
        AppTextField(
          controller: nameController,
          hintText: 'Recipient name',
          onChanged: (_) => onChanged(),
        ),
        const SizedBox(height: 10),
        AppTextField(
          controller: phoneController,
          hintText: '20 987 6543',
          keyboardType: TextInputType.phone,
          onChanged: (_) => onChanged(),
          prefix: Padding(
            padding: const EdgeInsets.only(left: 16, right: 8),
            child: Text(
              '+233',
              style: context.text.label.copyWith(color: context.soma.textSecondary),
            ),
          ),
        ),
        const SizedBox(height: 22),
        Text('Package size', style: context.text.labelBold),
        const SizedBox(height: 12),
        Row(
          children: [
            for (final s in PackageSize.values) ...[
              Expanded(
                child: _SizeChip(
                  size: s,
                  selected: s == size,
                  onTap: () => onSize(s),
                ),
              ),
              if (s != PackageSize.large) const SizedBox(width: 10),
            ],
          ],
        ),
      ],
    );
  }
}

class _SizeChip extends StatelessWidget {
  const _SizeChip({required this.size, required this.selected, required this.onTap});

  final PackageSize size;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: selected ? context.soma.primaryTint : context.soma.surface,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
          border: Border.all(
            color: selected ? context.soma.primary : context.soma.border,
            width: 1.5,
          ),
        ),
        child: Text(
          size.label,
          style: context.text.label.copyWith(
            color: selected ? context.soma.primary : context.soma.ink,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
    );
  }
}
