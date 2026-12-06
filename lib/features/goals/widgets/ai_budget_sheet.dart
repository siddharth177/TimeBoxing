import 'package:flutter/material.dart';

import '../../../core/theme/app_colors.dart';
import '../../../core/theme/app_text_styles.dart';
import '../../../shared/widgets/tb_button.dart';

/// Asks how many hours a week the user can give a goal before the AI plans
/// it, so the plan is sized to real time instead of ambition.
/// Returns the chosen hours, or null if dismissed.
Future<int?> showAiBudgetSheet(
  BuildContext context, {
  required int freeHoursPerWeek,
  required bool fromHistory,
}) => showModalBottomSheet<int>(
  context: context,
  isScrollControlled: true,
  builder: (_) =>
      _AiBudgetSheet(freeHours: freeHoursPerWeek, fromHistory: fromHistory),
);

const _options = [1, 2, 3, 5, 8, 12];

class _AiBudgetSheet extends StatefulWidget {
  const _AiBudgetSheet({required this.freeHours, required this.fromHistory});

  final int freeHours;
  final bool fromHistory;

  @override
  State<_AiBudgetSheet> createState() => _AiBudgetSheetState();
}

class _AiBudgetSheetState extends State<_AiBudgetSheet> {
  late int _hours = _options.lastWhere(
    (h) => h <= (widget.freeHours / 4).clamp(1, 5),
    orElse: () => 1,
  );

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final tight = _hours > widget.freeHours;
    return Padding(
      padding: EdgeInsets.fromLTRB(
        24,
        24,
        24,
        MediaQuery.viewInsetsOf(context).bottom + 28,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'How much time can this goal get?',
            style: AppTextStyles.headingSm(),
          ),
          const SizedBox(height: 6),
          Text(
            widget.fromHistory
                ? 'Your last two weeks left about ${widget.freeHours}h a week unboxed, shared by all your goals.'
                : 'Your day boundaries allow about ${widget.freeHours}h a week, before chores.',
            style: AppTextStyles.textSm(color: scheme.onSurfaceVariant),
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final h in _options)
                ChoiceChip(
                  label: Text('${h}h / week'),
                  selected: _hours == h,
                  onSelected: (_) => setState(() => _hours = h),
                ),
            ],
          ),
          if (tight) ...[
            const SizedBox(height: 12),
            Text(
              'That is more than your free time. The plan will not fit unless something else moves.',
              style: AppTextStyles.textSm(color: AppColors.orange40),
            ),
          ],
          const SizedBox(height: 20),
          TbButton(
            label: 'Plan with ${_hours}h a week',
            onPressed: () => Navigator.pop(context, _hours),
          ),
        ],
      ),
    );
  }
}
