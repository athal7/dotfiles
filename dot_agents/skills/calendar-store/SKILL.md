---
name: calendar-store
description: Use when you need to read macOS Calendar data — what is on a date, whether an event still exists, how many events a source wrote — and `ical` returns "Calendar access denied". Query the local Calendar SQLite store read-only instead of asking for TCC.
license: MIT
---

`ical` is TCC-gated. In tmux, agent, or LaunchAgent shells it fails with `Calendar access denied. Grant access in System Settings > Privacy & Security > Calendars`. Do not ask the user to grant it, do not run `tccutil reset`, and do not conclude calendar data is unavailable — the store is world-readable to the user's own processes.

## Read it

```bash
DB="$HOME/Library/Group Containers/group.com.apple.calendar/Calendar.sqlitedb"
sqlite3 -readonly "$DB" "select ROWID, title from Calendar order by ROWID;"
```

From Python, open read-only by URI so no journal or lock is ever created:

```python
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
```

NEVER open this database read-write, and never copy it while Calendar.app is running expecting a consistent snapshot — the `-wal` file holds recent commits.

## Schema traps

- **Timestamps are Core Data seconds since 2001-01-01 UTC**, not Unix. `datetime(2001,1,1,tzinfo=utc) + timedelta(seconds=start_date)`.
- **Notes are in `description`.** There is no `notes` column on `CalendarItem`.
- **Calendar titles are not unique** — duplicates like two `US Holidays` and per-account calendars named after an email address are normal. Resolve a calendar to its `ROWID` first, then filter `CalendarItem.calendar_id` by that integer. Matching by title alone silently merges unrelated calendars.
- **Recurring events are one master row** in `CalendarItem` plus rows in `Recurrence`. For "what is on this date", also read `OccurrenceCache` (`day`, `occurrence_start_date`, `event_id`); it is a cache, so treat a miss there as inconclusive and fall back to `start_date` range queries.
- **There are no tombstones.** An event that is absent from `CalendarItem` was deleted (or never synced); you cannot recover what it was or when it went.
- `status` is 0/1/2 in normal data (none/confirmed/tentative; 3 is canceled). Do not filter on it to mean "real event" — most rows are 1 and filtering drops legitimate items. `hidden=1` is rare (9 rows here) and safe to exclude.
- `entity_type` is 2 for events in this store; the `Calendar` table still contains a `Scheduled Reminders` calendar, so filter by `calendar_id` rather than assuming every row is an event.

## Cross-checking other layers

Reminders live in a different store — use `remindctl` (see the `reminders` skill), not this database.

To tell "the event was rejected" from "only the reminder was rejected", match a reminder title's event name and month/day against `CalendarItem.summary` + `start_date` in the target calendar: an event still present with its reminder deleted means the reminder layer is the unwanted one, and that split is usually the whole question being asked.
