"""Build-your-own-app facade: bring records, ask as-of questions."""
from __future__ import annotations

from .agent import TemporalMemoryAgent
from .schemas import MemoryRecord
from .store import TemporalMemory


class TemporalMemoryApp:
    """Minimal library entry point.

    >>> app = TemporalMemoryApp()
    >>> _ = app.remember("Maya Chen", "home city", "Denver",
    ...              event_time="2025-01-10", ingested_at="2025-01-12",
    ...              source="email", reliability=0.7)
    >>> _ = app.remember("Maya Chen", "home city", "Austin",
    ...              event_time="2025-05-01", ingested_at="2025-05-02",
    ...              source="HR system", reliability=0.95)
    >>> app.ask("Where does Maya live?", "Maya Chen", "home city",
    ...         as_of="2025-07-01").value
    'Austin'
    >>> app.ask("Where did Maya live?", "Maya Chen", "home city",
    ...         as_of="2025-02-01").value
    'Denver'
    """

    def __init__(self, records: list[MemoryRecord] | None = None):
        self.agent = TemporalMemoryAgent(TemporalMemory(records))
        self.memory = self.agent.memory

    @classmethod
    def from_records(cls, records: list[dict]) -> "TemporalMemoryApp":
        """Accept plain dicts from your database/API (MemoryRecord fields)."""
        return cls([MemoryRecord(**r) for r in records])

    def remember(self, *args, **kwargs):
        return self.agent.remember(*args, **kwargs)

    def correct(self, *args, **kwargs):
        return self.agent.correct(*args, **kwargs)

    def retract(self, *args, **kwargs):
        return self.agent.retract(*args, **kwargs)

    def ask(self, question, subject, predicate, as_of, known_at=None):
        return self.agent.ask(question, subject, predicate, as_of,
                              known_at=known_at)

    def timeline(self, subject, predicate):
        return self.agent.timeline(subject, predicate)
