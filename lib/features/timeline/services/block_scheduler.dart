import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/utils/date_utils.dart';
import '../../../services/calendar_service.dart';
import '../../../services/notification_service.dart';
import '../../settings/providers/settings_provider.dart';
import '../../timeboxing/models/task.dart';
import '../../timeboxing/providers/task_provider.dart';
import '../models/time_block.dart';
import '../providers/timeline_provider.dart';

/// Default lead time for a block reminder when the task has none set.
const kDefaultReminderMinutes = 5;

/// Checks a proposed block against the timeboxing rules: it must end after it
/// starts, stay inside the user's day boundaries and not overlap any other
/// block that day. Returns a user-facing message, or null when valid.
String? validateBlock({
  required DateTime start,
  required DateTime end,
  required List<TimeBlock> existing,
  required int dayStartHour,
  required int dayEndHour,
  String? ignoreId,
}) {
  if (!end.isAfter(start)) return 'End time must be after start time.';
  final day = dateOnly(start);
  final dayStart = DateTime(day.year, day.month, day.day, dayStartHour);
  // dayEndHour can be 24 (midnight at the end of the day).
  final dayEnd = DateTime(day.year, day.month, day.day, dayEndHour);
  if (start.isBefore(dayStart) || end.isAfter(dayEnd)) {
    return 'Outside your day (${_fmtHour(dayStartHour)} – ${_fmtHour(dayEndHour)}). '
        'Adjust Day Boundaries in Settings to box this time.';
  }
  final clash = existing
      .where((b) => b.id != ignoreId && b.overlaps(start, end))
      .firstOrNull;
  if (clash == null) return null;
  return 'Overlaps "${clash.title}". Time is fixed, pick a free slot.';
}

String _fmtHour(int h) {
  if (h == 0 || h == 24) return '12 AM';
  if (h == 12) return '12 PM';
  return h < 12 ? '$h AM' : '${h - 12} PM';
}

/// Minutes left in the user's day after everything already boxed.
({int total, int boxed, int chores, int priorities, int free}) timeBudget({
  required List<TimeBlock> dayBlocks,
  required int dayStartHour,
  required int dayEndHour,
}) {
  final total = (dayEndHour - dayStartHour).clamp(0, 24) * 60;
  var chores = 0, priorities = 0, other = 0;
  for (final b in dayBlocks) {
    final m = b.duration.inMinutes;
    switch (b.type) {
      case TimeBlockType.chore:
        chores += m;
      case TimeBlockType.task:
        priorities += m;
      case TimeBlockType.recurring || TimeBlockType.free:
        other += m;
    }
  }
  final boxed = chores + priorities + other;
  return (
    total: total,
    boxed: boxed,
    chores: chores,
    priorities: priorities,
    free: (total - boxed).clamp(0, total),
  );
}

/// First gap of [length] on [day] that starts no earlier than [notBefore],
/// aligned to [snapMinutes] and inside the day boundaries. Null when the day
/// has no room left, which is exactly the signal timeboxing wants to surface.
DateTime? nextFreeSlot({
  required DateTime day,
  required List<TimeBlock> dayBlocks,
  required Duration length,
  required int dayStartHour,
  required int dayEndHour,
  required int snapMinutes,
  DateTime? notBefore,
}) {
  final d = dateOnly(day);
  final dayEnd = DateTime(d.year, d.month, d.day, dayEndHour);
  var t = DateTime(d.year, d.month, d.day, dayStartHour);
  // Built from calendar fields (not midnight + Duration) to stay DST-safe.
  DateTime at(int minuteOfDay) =>
      DateTime(d.year, d.month, d.day, 0, minuteOfDay);
  int snapUp(int m) => (m / snapMinutes).ceil() * snapMinutes;
  if (notBefore != null && notBefore.isAfter(t)) {
    t = at(snapUp(notBefore.hour * 60 + notBefore.minute));
  }
  final sorted = [...dayBlocks]
    ..sort((a, b) => a.startTime.compareTo(b.startTime));
  while (!t.add(length).isAfter(dayEnd)) {
    final end = t.add(length);
    final clash = sorted.where((b) => b.overlaps(t, end)).firstOrNull;
    if (clash == null) return t;
    // Jump past the clashing block, re-aligned to the snap grid.
    final endsNextDay = !isSameDay(clash.endTime, d);
    t = at(
      snapUp(
        endsNextDay ? 24 * 60 : clash.endTime.hour * 60 + clash.endTime.minute,
      ),
    );
  }
  return null;
}

/// Unboxed minutes per week, estimated from the last [lookbackDays] days that
/// had any blocks (so a week off doesn't count as "free"). Without history,
// /// the whole day window counts as free.
({int minutes, bool fromHistory}) estimateWeeklyFreeMinutes({
  required List<TimeBlock> blocks,
  required DateTime now,
  required int dayStartHour,
  required int dayEndHour,
  int lookbackDays = 14,
}) {
  final window = (dayEndHour - dayStartHour).clamp(0, 24) * 60;
  final today = dateOnly(now);
  final boxedByDay = <String, int>{};
  for (final b in blocks) {
    final day = dateOnly(b.startTime);
    final inWindow =
        day.isBefore(today) && !day.isBefore(addDays(today, -lookbackDays));
    if (!inWindow) continue;
    final key = dateKey(day);
    boxedByDay[key] = (boxedByDay[key] ?? 0) + b.duration.inMinutes;
  }
  if (boxedByDay.isEmpty) return (minutes: window * 7, fromHistory: false);
  final avgBoxed =
      boxedByDay.values.reduce((a, b) => a + b) / boxedByDay.length;
  final freePerDay = (window - avgBoxed).clamp(0, window.toDouble());
  return (minutes: (freePerDay * 7).round(), fromHistory: true);
}

final weeklyFreeTimeProvider = Provider<({int minutes, bool fromHistory})>((
  ref,
) {
  final settings = ref.watch(appSettingsProvider);
  return estimateWeeklyFreeMinutes(
    blocks: ref.watch(timeBlocksProvider).value ?? const [],
    now: DateTime.now(),
    dayStartHour: settings.dayStartHour,
    dayEndHour: settings.dayEndHour,
  );
});

final blockSchedulerProvider = Provider<BlockScheduler>(BlockScheduler.new);

/// Single entry point for every block write, so validation, reminders and
/// calendar sync behave the same no matter which sheet created the block.
class BlockScheduler {
  BlockScheduler(this._ref);

  final Ref _ref;

  TimeBlocksRepository? get _repo => _ref.read(timeBlocksRepoProvider);

  AppSettings get _settings => _ref.read(appSettingsProvider);

  List<TimeBlock> _blocksOn(DateTime day) =>
      (_ref.read(timeBlocksProvider).value ?? [])
          .where((b) => isSameDay(b.startTime, day))
          .toList();

  String? validate(DateTime start, DateTime end, {String? ignoreId}) =>
      validateBlock(
        start: start,
        end: end,
        existing: _blocksOn(start),
        dayStartHour: _settings.dayStartHour,
        dayEndHour: _settings.dayEndHour,
        ignoreId: ignoreId,
      );

  /// Saves [block]. Returns an error message when the rules reject it.
  Future<String?> create(TimeBlock block, {int? reminderMinutes}) async {
    final repo = _repo;
    if (repo == null) return 'You need to be signed in.';
    final error = validate(block.startTime, block.endTime);
    if (error != null) return error;
    await repo.add(block);
    await _scheduleReminder(block, reminderMinutes);
    await _syncCalendar(block);
    return null;
  }

  Future<String?> reschedule(
    TimeBlock block,
    DateTime start,
    DateTime end, {
    int? reminderMinutes,
  }) async {
    final repo = _repo;
    if (repo == null) return 'You need to be signed in.';
    final error = validate(start, end, ignoreId: block.id);
    if (error != null) return error;
    await _deleteCalendarEvent(block);
    final updated = block.copyWith(
      startTime: start,
      endTime: end,
      calendarEventId: null,
      calendarId: null,
    );
    await repo.update(updated);
    await NotificationService.cancelBlock(block.id);
    await _scheduleReminder(updated, reminderMinutes);
    await _syncCalendar(updated);
    return null;
  }

  Future<void> remove(TimeBlock block) async {
    await NotificationService.cancelBlock(block.id);
    await _deleteCalendarEvent(block);
    await _repo?.delete(block.id);
  }

  /// Deletes a task together with its blocks, reminders and calendar events.
  Future<void> deleteTask(Task task) async {
    final blocks = (_ref.read(timeBlocksProvider).value ?? []).where(
      (b) => b.taskId == task.id,
    );
    for (final b in blocks) {
      await NotificationService.cancelBlock(b.id);
      await _deleteCalendarEvent(b);
    }
    // TasksRepository.delete removes the task and its blocks in one batch.
    await _ref.read(tasksRepoProvider)?.delete(task.id);
  }

  /// Marks a block (and its linked task) done or not done.
  Future<void> setCompleted(TimeBlock block, bool done) async {
    await _repo?.setCompleted(block.id, done);
    if (block.taskId != null) {
      await _ref.read(tasksRepoProvider)?.setCompleted(block.taskId!, done);
    }

    if (done) await NotificationService.cancelBlock(block.id);
  }

  Future<void> _scheduleReminder(TimeBlock block, int? minutes) async {
    if (!_settings.notificationsEnabled) return;
    try {
      await NotificationService.scheduleBlockReminder(
        blockId: block.id,
        title: block.title,
        startTime: block.startTime,
        minutesBefore: minutes ?? kDefaultReminderMinutes,
      );
    } catch (e) {
      debugPrint('[BlockScheduler] reminder failed: $e');
    }
  }

  Future<void> _syncCalendar(TimeBlock block) async {
    if (!_settings.calendarSyncEnabled) return;
    try {
      final res = await CalendarService.instance.addBlock(block);
      if (res != null) {
        await _repo?.update(
          block.copyWith(
            calendarId: res.calendarId,
            calendarEventId: res.eventId,
          ),
        );
      }
    } catch (e) {
      debugPrint('[BlockScheduler] calendar sync failed: $e');
    }
  }

  Future<void> _deleteCalendarEvent(TimeBlock block) async {
    if (block.calendarId == null || block.calendarEventId == null) return;
    try {
      await CalendarService.instance.deleteBlock(
        block.calendarId!,
        block.calendarEventId!,
      );
    } catch (e) {
      debugPrint('[BlockScheduler] calendar delete failed: $e');
    }
  }
}
