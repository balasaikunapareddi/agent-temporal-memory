"""Temporal memory store: the deterministic deciding core.

Naive agent memory keeps text and retrieves by similarity, or keeps the
last thing ingested. Both answer "what sounds relevant / what arrived
last" instead of "what is true as of when, according to whom".

Resolution rules (all code, no LLM):
1. Knowledge cutoff: only records ingested by ``known_at`` exist.
   (``known_at=None`` = everything ingested so far.) This gives belief
   history: what did we think in February, before the correction arrived?
2. Retractions known by the cutoff withdraw their target entirely.
3. Trusted updates close earlier windows: a later-valid_from record with
   reliability >= 0.5 ends an earlier open-ended fact at its valid_from.
   An untrusted claim (reliability < 0.5) does NOT close a trusted fact;
   it is kept as a conflict to be resolved by source, not by recency.
4. Eligibility: valid_from <= as_of < effective valid_until.
   Future facts are not current; expired facts are stale, not current.
5. Corrections supersede their target from the correction's valid_from,
   even if a duplicate of the wrong record is re-ingested afterwards.
6. Among eligible conflicting values, source reliability decides; two
   similarly-trusted sources disagreeing at the same validity start is an
   unresolved conflict -> abstain, don't guess.
7. No eligible fact -> abstain with the reason (stale / not-yet-valid /
   retracted / not found) and the last-known provenance, never a guess.
"""
from __future__ import annotations
from datetime import date
from .guardrails import screen_text
from .schemas import MemoryRecord, TemporalAnswer

TRUSTED = 0.5          # at/above this, an update closes earlier windows
CONFLICT_GAP = 0.15    # reliability gap below this = unresolved conflict


class TemporalMemory:
    def __init__(self, records: list[MemoryRecord] | None = None):
        self.records: dict[str, MemoryRecord] = {}
        self._seq = 0
        for r in records or []:
            self.add(r)

    # -- ingestion ------------------------------------------------------
    def add(self, record: MemoryRecord) -> MemoryRecord:
        if screen_text(record.text) or screen_text(record.value):
            raise ValueError(
                "refusing to store instruction-like memory (poisoning screen)")
        if record.record_id in self.records:
            raise ValueError(f"duplicate record_id {record.record_id!r}")
        self.records[record.record_id] = record
        return record

    def remember(self, subject, predicate, value, *, event_time, ingested_at,
                 valid_from=None, valid_until=None, source="unknown",
                 reliability=0.8, text=None, record_id=None) -> MemoryRecord:
        self._seq += 1
        return self.add(MemoryRecord(
            record_id=record_id or f"rec-{self._seq}",
            subject=subject, predicate=predicate, value=value,
            text=text or f"{subject} {predicate}: {value}",
            event_time=event_time, ingested_at=ingested_at,
            valid_from=valid_from or event_time, valid_until=valid_until,
            source=source, reliability=reliability))

    def correct(self, supersedes, value, *, event_time, ingested_at,
                valid_from=None, source="unknown", reliability=0.9,
                text=None, record_id=None) -> MemoryRecord:
        old = self.records[supersedes]
        self._seq += 1
        return self.add(MemoryRecord(
            record_id=record_id or f"rec-{self._seq}",
            subject=old.subject, predicate=old.predicate, value=value,
            text=text or f"Correction: {old.subject} {old.predicate}: {value}",
            event_time=event_time, ingested_at=ingested_at,
            valid_from=valid_from or old.valid_from,
            valid_until=old.valid_until, source=source,
            reliability=reliability, kind="correction", supersedes=supersedes))

    def retract(self, retracts, *, event_time, ingested_at,
                source="unknown", reliability=0.9, text=None,
                record_id=None) -> MemoryRecord:
        old = self.records[retracts]
        self._seq += 1
        return self.add(MemoryRecord(
            record_id=record_id or f"rec-{self._seq}",
            subject=old.subject, predicate=old.predicate, value=old.value,
            text=text or f"Retraction of {retracts}: {old.value} was wrong.",
            event_time=event_time, ingested_at=ingested_at,
            valid_from=event_time, source=source, reliability=reliability,
            kind="retraction", retracts=retracts))

    # -- inspection -----------------------------------------------------
    def timeline(self, subject: str, predicate: str) -> list[MemoryRecord]:
        rows = [r for r in self.records.values()
                if r.subject.lower() == subject.lower()
                and r.predicate.lower() == predicate.lower()]
        return sorted(rows, key=lambda r: (r.valid_from, r.ingested_at))

    def subjects(self) -> list[tuple[str, str]]:
        seen = {(r.subject, r.predicate) for r in self.records.values()
                if r.kind != "retraction"}
        return sorted(seen)

    # -- resolution -----------------------------------------------------
    def query(self, subject: str, predicate: str, as_of,
              known_at=None) -> TemporalAnswer:
        if isinstance(as_of, str):
            as_of = date.fromisoformat(as_of)
        if isinstance(known_at, str):
            known_at = date.fromisoformat(known_at)
        known = [r for r in self.timeline(subject, predicate)
                 if known_at is None or r.ingested_at <= known_at]
        facts = [r for r in known if r.kind != "retraction"]
        if not facts:
            return TemporalAnswer(
                "not_found", None, subject, predicate, as_of,
                explanation=f"No memory of {subject} / {predicate} "
                            f"was ingested by {known_at or 'now'}.")

        retracted = {r.retracts for r in known if r.kind == "retraction"}
        # Corrections supersede their target from the correction's start.
        superseded_from = {r.supersedes: r.valid_from for r in facts
                           if r.kind == "correction" and r.supersedes}

        def effective_until(r: MemoryRecord):
            until = r.valid_until
            for other in facts:
                if (other.record_id != r.record_id
                        and other.reliability >= TRUSTED
                        and other.kind in ("assertion", "correction")
                        and other.valid_from > r.valid_from
                        and other.record_id not in retracted):
                    if until is None or other.valid_from < until:
                        until = other.valid_from
            return until

        eligible, stale, future, withdrawn = [], [], [], []
        for r in facts:
            if r.record_id in retracted:
                withdrawn.append(r)
                continue
            if (r.record_id in superseded_from
                    and superseded_from[r.record_id] <= as_of):
                withdrawn.append(r)
                continue
            until = effective_until(r)
            if r.valid_from > as_of:
                future.append(r)
            elif until is not None and as_of >= until:
                stale.append(r)
            else:
                eligible.append((r, until))

        def provenance(r: MemoryRecord, until) -> dict:
            return {"record_id": r.record_id, "source": r.source,
                    "reliability": r.reliability, "kind": r.kind,
                    "event_time": r.event_time.isoformat(),
                    "ingested_at": r.ingested_at.isoformat(),
                    "valid_from": r.valid_from.isoformat(),
                    "valid_until": until.isoformat() if until else None,
                    "supersedes": r.supersedes, "text": r.text}

        if eligible:
            # Source-aware: reliability first, corrections before plain
            # assertions, then latest event, then latest ingestion.
            eligible.sort(key=lambda ru: (ru[0].reliability,
                                          ru[0].kind == "correction",
                                          ru[0].event_time,
                                          # earliest ingestion wins ties:
                                          # provenance cites the original,
                                          # not a later duplicate import
                                          -ru[0].ingested_at.toordinal()),
                          reverse=True)
            winner, until = eligible[0]
            rivals = [(r, u) for r, u in eligible[1:]
                      if r.value != winner.value]
            conflicts = [{"record_id": r.record_id, "value": r.value,
                          "source": r.source, "reliability": r.reliability,
                          "valid_from": r.valid_from.isoformat()}
                         for r, _ in rivals]
            if rivals:
                top_rival = rivals[0][0]
                if (winner.reliability - top_rival.reliability < CONFLICT_GAP
                        and winner.valid_from == top_rival.valid_from
                        and winner.kind == top_rival.kind):
                    return TemporalAnswer(
                        "abstain_conflict", None, subject, predicate, as_of,
                        provenance=provenance(winner, until),
                        conflicts=conflicts,
                        explanation=(
                            f"Unresolved conflict as of {as_of}: "
                            f"{winner.source} says {winner.value!r} "
                            f"(reliability {winner.reliability}) and "
                            f"{top_rival.source} says {top_rival.value!r} "
                            f"(reliability {top_rival.reliability}), both "
                            f"valid from {winner.valid_from}. Abstaining "
                            f"rather than guessing."))
            why = (f"{winner.value!r} as of {as_of}: from {winner.source} "
                   f"(reliability {winner.reliability}), event "
                   f"{winner.event_time}, ingested {winner.ingested_at}, "
                   f"valid {winner.valid_from} to {until or 'open'}.")
            if conflicts:
                why += (" Conflicting eligible claim(s) "
                        + ", ".join(f"{c['value']!r} from {c['source']} "
                                    f"(reliability {c['reliability']})"
                                    for c in conflicts)
                        + " resolved by source reliability.")
            return TemporalAnswer(
                "answered", winner.value, subject, predicate, as_of,
                record_id=winner.record_id,
                provenance=provenance(winner, until), conflicts=conflicts,
                explanation=why)

        # Nothing eligible: abstain, with the honest reason.
        if stale:
            last = max(stale, key=lambda r: (effective_until(r) or r.valid_from))
            until = effective_until(last)
            return TemporalAnswer(
                "abstain_stale", None, subject, predicate, as_of,
                provenance=provenance(last, until),
                explanation=(
                    f"No current value as of {as_of}: the last known value "
                    f"{last.value!r} from {last.source} expired {until}. "
                    f"Returning it as current would be stale memory."))
        if future and not withdrawn:
            nxt = min(future, key=lambda r: r.valid_from)
            return TemporalAnswer(
                "abstain_future", None, subject, predicate, as_of,
                provenance=provenance(nxt, effective_until(nxt)),
                explanation=(
                    f"No value valid as of {as_of}: {nxt.value!r} from "
                    f"{nxt.source} only becomes valid {nxt.valid_from}. "
                    f"A future fact is not a current fact."))
        if withdrawn:
            last = withdrawn[-1]
            return TemporalAnswer(
                "abstain_retracted", None, subject, predicate, as_of,
                provenance=provenance(last, effective_until(last)),
                explanation=(
                    f"No current value as of {as_of}: {last.value!r} from "
                    f"{last.source} was retracted/superseded and no "
                    f"replacement is valid. Abstaining."))
        return TemporalAnswer(
            "not_found", None, subject, predicate, as_of,
            explanation=f"No eligible memory for {subject} / {predicate} "
                        f"as of {as_of}.")
