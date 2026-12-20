"""Typed schemas. User/document text is parsed into these, never executed."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import date


def _d(v):
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v))


@dataclass(frozen=True)
class MemoryRecord:
    """One remembered fact, with the times naive memory usually throws away.

    event_time:   when the fact became true / the event happened.
    ingested_at:  when this system learned it (an old email can arrive today).
    valid_from / valid_until: the window in which the value is true
                  (valid_until=None means open-ended, until superseded).
    reliability:  0..1 trust in the source (official system ~0.95,
                  the person themselves ~0.8, a rumor ~0.3).
    kind:         assertion | correction | retraction.
    supersedes:   record_id this correction replaces.
    retracts:     record_id this retraction withdraws.
    """
    record_id: str
    subject: str
    predicate: str
    value: str
    text: str
    event_time: date
    ingested_at: date
    valid_from: date
    valid_until: date | None = None
    source: str = "unknown"
    reliability: float = 0.8
    kind: str = "assertion"
    supersedes: str | None = None
    retracts: str | None = None

    def __post_init__(self):
        object.__setattr__(self, "event_time", _d(self.event_time))
        object.__setattr__(self, "ingested_at", _d(self.ingested_at))
        object.__setattr__(self, "valid_from", _d(self.valid_from))
        if self.valid_until is not None:
            object.__setattr__(self, "valid_until", _d(self.valid_until))
            if self.valid_until <= self.valid_from:
                raise ValueError("valid_until must be after valid_from")
        if not 0.0 <= self.reliability <= 1.0:
            raise ValueError("reliability must be in [0, 1]")
        if self.kind not in ("assertion", "correction", "retraction"):
            raise ValueError(f"unknown kind {self.kind!r}")
        if self.kind == "retraction" and not self.retracts:
            raise ValueError("a retraction must name the record it retracts")

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("event_time", "ingested_at", "valid_from", "valid_until"):
            d[k] = d[k].isoformat() if d[k] else None
        return d


@dataclass
class TemporalAnswer:
    """Deterministic resolution result. The LLM never decides this."""
    status: str            # answered | abstain_stale | abstain_future |
                           # abstain_retracted | abstain_conflict | not_found
    value: str | None
    subject: str
    predicate: str
    as_of: date
    record_id: str | None = None
    provenance: dict = field(default_factory=dict)
    conflicts: list = field(default_factory=list)
    explanation: str = ""
    mode: str = "offline-deterministic"
    text: str = ""

    @property
    def answered(self) -> bool:
        return self.status == "answered"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["as_of"] = self.as_of.isoformat()
        return d
