import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../../core/theme/spacing.dart';
import '../../../core/theme/typography.dart';
import '../../../shared/widgets/primary_button.dart';
import '../../../shared/widgets/soma_back_button.dart';
import 'booking_controller.dart';
import '../../../core/theme/palette.dart';

/// Screen 07 — pick up now or schedule for later.
class ScheduleScreen extends ConsumerStatefulWidget {
  const ScheduleScreen({super.key});

  @override
  ConsumerState<ScheduleScreen> createState() => _ScheduleScreenState();
}

class _ScheduleScreenState extends ConsumerState<ScheduleScreen> {
  bool _now = true;
  DateTime? _scheduledAt;

  Future<void> _pickLater() async {
    final date = await showDatePicker(
      context: context,
      firstDate: DateTime.now(),
      lastDate: DateTime.now().add(const Duration(days: 14)),
      initialDate: DateTime.now(),
    );
    if (date == null) return;
    if (!mounted) return;
    final time = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.now(),
    );
    if (time == null) return;
    setState(() {
      _now = false;
      _scheduledAt = DateTime(
        date.year,
        date.month,
        date.day,
        time.hour,
        time.minute,
      );
    });
  }

  void _continue() {
    ref
        .read(bookingControllerProvider.notifier)
        .setSchedule(_now ? null : _scheduledAt);
    context.push('/book/confirm');
  }

  @override
  Widget build(BuildContext context) {
    final laterLabel = _scheduledAt == null
        ? 'Choose a date & time'
        : DateFormat('EEE d MMM, h:mm a').format(_scheduledAt!);

    return Scaffold(
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) => SingleChildScrollView(
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: constraints.maxHeight),
              child: IntrinsicHeight(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(22, 6, 22, 22),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          const SomaBackButton(),
                          const SizedBox(width: 14),
                          Text('Pickup time', style: context.text.h3),
                        ],
                      ),
                      const SizedBox(height: 26),
                      Text('When should the rider come?', style: context.text.h2),
                      const SizedBox(height: 24),
                      _ScheduleOption(
                        icon: Icons.flash_on,
                        title: 'Pick up now',
                        subtitle: 'A rider arrives in ~8 min',
                        selected: _now,
                        onTap: () => setState(() => _now = true),
                      ),
                      const SizedBox(height: 14),
                      _ScheduleOption(
                        icon: Icons.schedule,
                        title: 'Schedule for later',
                        subtitle: laterLabel,
                        selected: !_now,
                        onTap: _pickLater,
                      ),
                      const Spacer(),
                      PrimaryButton(
                        label: 'Continue',
                        trailingArrow: true,
                        onPressed: _continue,
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _ScheduleOption extends StatelessWidget {
  const _ScheduleOption({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.selected,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.all(18),
        decoration: BoxDecoration(
          color: selected ? context.soma.primaryTint : context.soma.surface,
          borderRadius: BorderRadius.circular(SomaSpacing.radiusCard),
          border: Border.all(
            color: selected ? context.soma.primary : context.soma.border,
            width: 1.5,
          ),
        ),
        child: Row(
          children: [
            Container(
              width: 46,
              height: 46,
              decoration: BoxDecoration(
                color: selected ? context.soma.primary : context.soma.surfaceRaised,
                borderRadius: BorderRadius.circular(13),
              ),
              child: Icon(
                icon,
                color: selected
                    ? context.soma.onPrimary
                    : context.soma.textSecondary,
              ),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: context.text.titleM),
                  const SizedBox(height: 2),
                  Text(subtitle, style: context.text.caption),
                ],
              ),
            ),
            if (selected)
              Icon(
                Icons.check_circle,
                color: context.soma.primary,
                size: 24,
              ),
          ],
        ),
      ),
    );
  }
}
