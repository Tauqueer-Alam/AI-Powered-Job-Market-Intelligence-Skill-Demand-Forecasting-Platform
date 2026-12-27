"""Posting-date evidence and daily employer coverage shared by trends and models."""
from collections import defaultdict
from datetime import date, datetime, UTC, timedelta
from hashlib import sha256

from sqlalchemy import select

from app.models.entities import FeedCheck

# Bulk archive dates and creation timestamps are useful for provenance only.
UNDATED_SOURCES = ("youth4work", "lever")
DATED_BOARDS = ("greenhouse", "ashby")


def panel_days(session, start: date, end: date):
    panels = defaultdict(set)
    interrupted = set()
    for row in session.scalars(select(FeedCheck).where(
        FeedCheck.day.between(start, end), FeedCheck.source.in_(DATED_BOARDS),
    )):
        if row.status == "complete":
            panels[row.day].add((row.source, row.board))
        else:
            interrupted.add(row.day)
    return {day: sha256(repr(sorted(names)).encode()).hexdigest() for day, names in panels.items() if day not in interrupted}


def coverage(days, first: date, last: date):
    """One unchanged panel on every day. An outage or panel change starts a new series."""
    if last < first or last >= datetime.now(UTC).date() or (last - first).days >= len(days):
        return None
    panel = days.get(first)
    if not panel:
        return None
    if all(days.get(first + timedelta(days=i)) == panel for i in range((last - first).days + 1)):
        return panel
    return None
