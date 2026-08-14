"""Opening-hours arithmetic: a store's weekly schedule, in minutes.

A seller who has to remember to press "open" every morning and "close" every
night eventually forgets one, and a store left open overnight takes orders
nobody is there to cook. So the schedule is the source of truth: the seller
writes down when they trade, and openness is *derived* from the clock every
time it is read — never flipped by a background job that could miss a tick,
run late, or fire twice.

The unit is a :class:`Window`: a half-open interval ``[opens_at, closes_at)``
of minutes since midnight, on one weekday (``0`` = Monday, matching
:meth:`datetime.date.weekday`). ``closes_at`` may be ``1440`` — midnight at the
*end* of the day — which is how a window that runs to the end of the day is
written; a window that runs past midnight is split in two by
:func:`normalize`, so every stored window lives inside a single day and "is it
open?" stays one indexed comparison rather than a special case.

Ghana keeps GMT year-round, so UTC minutes are local minutes and no conversion
is needed (the same assumption ``sellers.stats`` makes). If OkadaDrop ever
crosses an offset, :func:`local_now` is the one function that has to learn
about it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

DAY_MINUTES = 24 * 60
WEEK_MINUTES = 7 * DAY_MINUTES

#: Monday-first, matching ``datetime.weekday()``.
WEEKDAY_NAMES: tuple[str, ...] = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)

_HHMM = re.compile(r"^([01]\d|2[0-4]):([0-5]\d)$")


def local_now() -> datetime:
    """Now, in the timezone the schedule is written in (see module docstring)."""
    return datetime.now(UTC)


def as_utc(moment: datetime) -> datetime:
    """``moment`` with a timezone, assuming UTC when it has none.

    SQLite hands back naive datetimes for ``DateTime(timezone=True)`` columns,
    and comparing one of those to an aware "now" raises rather than returning a
    wrong answer — so every comparison goes through here first.
    """
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def parse_hhmm(value: str) -> int:
    """``"08:30"`` → ``510``. ``"24:00"`` is midnight ending the day (``1440``)."""
    match = _HHMM.match(value.strip())
    if match is None:
        raise ValueError(f"{value!r} is not a time of day — use HH:MM, like 08:30.")
    hours, minutes = int(match.group(1)), int(match.group(2))
    total = hours * 60 + minutes
    if total > DAY_MINUTES:
        raise ValueError("24:00 is as late as a day goes.")
    return total


def format_hhmm(minutes: int) -> str:
    """``510`` → ``"08:30"``. The inverse of :func:`parse_hhmm`."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def minute_of_week(moment: datetime) -> int:
    """Where ``moment`` falls in the week, as minutes since Monday 00:00."""
    return moment.weekday() * DAY_MINUTES + moment.hour * 60 + moment.minute


@dataclass(frozen=True, order=True)
class Window:
    """One stretch of a weekday the store trades in — ``[opens_at, closes_at)``."""

    weekday: int
    opens_at: int
    closes_at: int

    @property
    def starts_at(self) -> int:
        """Its opening as a minute of the week."""
        return self.weekday * DAY_MINUTES + self.opens_at

    @property
    def ends_at(self) -> int:
        """Its closing as a minute of the week. May land on ``WEEK_MINUTES``."""
        return self.weekday * DAY_MINUTES + self.closes_at

    def covers(self, minute: int) -> bool:
        """Whether a minute of the week falls inside this window."""
        return self.starts_at <= minute < self.ends_at


def normalize(windows: list[Window]) -> list[Window]:
    """Tidy a seller's schedule into non-overlapping, single-day windows.

    Three things happen here, in order:

    * a window whose end is at or before its start is read as running *past
      midnight* (18:00–02:00 on Friday is Friday evening, not an error) and is
      split into a tail on its own day and a head on the next;
    * empty windows are dropped;
    * what is left is merged per day, so 08:00–12:00 and 11:00–15:00 saved
      together become one 08:00–15:00 rather than two overlapping rows that
      would each have to be checked.

    Windows touching across midnight (…–24:00 and 00:00–…) are deliberately
    *not* merged into one: they belong to different days, which is exactly how
    the day-indexed lookup wants them.
    """
    pieces: list[Window] = []
    for window in windows:
        weekday = window.weekday % 7
        opens = max(0, min(DAY_MINUTES, window.opens_at))
        closes = max(0, min(DAY_MINUTES, window.closes_at))
        if closes > opens:
            pieces.append(Window(weekday, opens, closes))
            continue
        # Wraps past midnight. The tail runs to the end of this day; the head
        # is what is left over on the next one.
        if opens < DAY_MINUTES:
            pieces.append(Window(weekday, opens, DAY_MINUTES))
        if closes > 0:
            pieces.append(Window((weekday + 1) % 7, 0, closes))

    merged: list[Window] = []
    for piece in sorted(pieces):
        last = merged[-1] if merged else None
        if last is not None and last.weekday == piece.weekday and piece.opens_at <= last.closes_at:
            merged[-1] = Window(
                last.weekday, last.opens_at, max(last.closes_at, piece.closes_at)
            )
        else:
            merged.append(piece)
    return merged


def covers(windows: list[Window], moment: datetime) -> bool:
    """Whether the schedule has the store trading at ``moment``."""
    minute = minute_of_week(moment)
    return any(window.covers(minute) for window in windows)


def _midnight(moment: datetime) -> datetime:
    """Monday 00:00 of ``moment``'s week — the origin minutes are counted from."""
    start_of_day = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    return start_of_day - timedelta(days=moment.weekday())


def next_open_at(windows: list[Window], moment: datetime) -> datetime | None:
    """When the store next opens, or ``None`` if the schedule is empty.

    Returns the *current* window's opening if it is open right now, so a caller
    showing "opens at…" should check :func:`covers` first.
    """
    if not windows:
        return None
    week_start = _midnight(moment)
    minute = minute_of_week(moment)
    ordered = sorted(windows)
    for window in ordered:
        if window.covers(minute):
            return week_start + timedelta(minutes=window.starts_at)
        if window.starts_at > minute:
            return week_start + timedelta(minutes=window.starts_at)
    # Nothing left this week — wrap around to the first window of the next one.
    return week_start + timedelta(minutes=WEEK_MINUTES + ordered[0].starts_at)


def next_close_at(windows: list[Window], moment: datetime) -> datetime | None:
    """When the store next shuts, or ``None`` if it is not open at ``moment``.

    Windows that meet at midnight are followed through: a bar open Friday
    20:00–24:00 and Saturday 00:00–02:00 closes at 02:00 on Saturday, not at
    midnight.
    """
    if not windows:
        return None
    week_start = _midnight(moment)
    minute = minute_of_week(moment)
    ordered = sorted(windows)
    current = next((w for w in ordered if w.covers(minute)), None)
    if current is None:
        return None

    end = current.ends_at
    # Follow the chain of windows that start exactly where the last one ended,
    # for at most a week so a 24/7 schedule terminates instead of looping.
    for _ in range(len(ordered)):
        following = next(
            (w for w in ordered if w.starts_at == end % WEEK_MINUTES), None
        )
        if following is None:
            break
        end += following.ends_at - following.starts_at
        if end - minute >= WEEK_MINUTES:
            return None  # open every hour of the week — it never shuts
    return week_start + timedelta(minutes=end)
