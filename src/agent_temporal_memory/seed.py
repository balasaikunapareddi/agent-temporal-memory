"""The demo story: one person, one fact, every temporal trap at once.

Maya Chen's home city:
  Jan  email says Denver            (true then)
  May  HR system says Austin        (she moved; true now)
  Jun  chat rumor says Portland     (low reliability, never true)
  Jun  announcement: Seattle from September (true later, not yet)
  Jul  the old January email is re-ingested (duplicate import)

As of 1 July 2025 the answer is Austin. Similarity retrieval picks a
verbose email, latest-ingested picks the duplicate Denver email,
latest-event picks future Seattle. Only temporal resolution says Austin,
and it can show its provenance.
"""
from __future__ import annotations
from datetime import date

from .benchmark import _verbose
from .schemas import MemoryRecord
from .store import TemporalMemory

SUBJECT, PREDICATE = "Maya Chen", "home city"
DEMO_AS_OF = date(2025, 7, 1)


def seed_records(include_old_email_duplicate: bool = False) -> list[MemoryRecord]:
    d = date
    records = [
        MemoryRecord(
            "email-jan", SUBJECT, PREDICATE, "Denver",
            _verbose(SUBJECT, PREDICATE, "Denver"),
            event_time=d(2025, 1, 10), ingested_at=d(2025, 1, 12),
            valid_from=d(2025, 1, 10), source="email", reliability=0.7),
        MemoryRecord(
            "hr-may", SUBJECT, PREDICATE, "Austin",
            "HR system field updated: Austin.",
            event_time=d(2025, 5, 1), ingested_at=d(2025, 5, 2),
            valid_from=d(2025, 5, 1), source="HR system", reliability=0.95),
        MemoryRecord(
            "rumor-jun", SUBJECT, PREDICATE, "Portland",
            _verbose(SUBJECT, PREDICATE, "Portland"),
            event_time=d(2025, 6, 10), ingested_at=d(2025, 6, 11),
            valid_from=d(2025, 6, 10), source="chat rumor", reliability=0.3),
        MemoryRecord(
            "announce-sep", SUBJECT, PREDICATE, "Seattle",
            _verbose(SUBJECT, PREDICATE, "Seattle"),
            event_time=d(2025, 9, 1), ingested_at=d(2025, 6, 15),
            valid_from=d(2025, 9, 1), source="announcement email",
            reliability=0.85),
    ]
    if include_old_email_duplicate:
        records.append(MemoryRecord(
            "email-jan-duplicate", SUBJECT, PREDICATE, "Denver",
            _verbose(SUBJECT, PREDICATE, "Denver"),
            event_time=d(2025, 1, 10), ingested_at=d(2025, 7, 1),
            valid_from=d(2025, 1, 10), source="email (duplicate import)",
            reliability=0.7))
    return records


def seed_memory(include_old_email_duplicate: bool = False) -> TemporalMemory:
    return TemporalMemory(seed_records(include_old_email_duplicate))
