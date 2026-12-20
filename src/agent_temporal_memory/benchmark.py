"""Benchmark: 50 memory sequences that break naive agent memory.

Five patterns x 10 domains. Every sequence is asked twice: a *current*
question and a *historical* question. Four strategies get the identical
records:

  similarity        TF-IDF over text (embedding-retrieval stand-in)
  latest_ingested   whatever arrived last
  latest_event      whatever has the newest event time
  temporal          this project (validity windows + source + corrections)

Patterns:
  out_of_order  an old email is ingested after the update it predates
  future        a change is announced now but only valid next quarter
  conflict      a low-reliability rumor contradicts the official system
  correction    a wrong value is corrected, then the wrong email is
                re-ingested (duplicate) after the correction
  expired       the only fact's validity window has ended (stale memory)

Fairness notes: ~30% of each pattern is an "easy" variant where the trap
is absent for one baseline (normal ingestion order, rumor before the
official update, no duplicate, ...), so no baseline is set up to score
zero. Verbose records are emails that repeat the question's wording;
terse records are structured system entries ("HRIS field = Austin") —
the common real-world mix, and exactly why similarity retrieval prefers
the stale email. All metadata is available to every strategy; the
baselines are defined by ignoring it. This is a synthetic benchmark:
it measures temporal-resolution behaviour, not open-world extraction.

Metrics per strategy: current accuracy, historical accuracy, stale
abstention (expired pattern, current question: correct = abstain),
provenance (cited record is the record that actually establishes the
expected answer).
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date

from .baselines import by_latest_event, by_latest_ingested, by_similarity
from .schemas import MemoryRecord
from .store import TemporalMemory

# subject, predicate, [values...], official source
DOMAINS = [
    ("Maya Chen", "home city", ["Denver", "Austin", "Seattle", "Portland"], "HR system"),
    ("Acme Corp", "account manager", ["Rita Patel", "Jonas Weber", "Lena Fischer", "Omar Haddad"], "CRM"),
    ("Project Falcon", "launch date", ["2025-03-01", "2025-06-15", "2025-09-01", "2025-11-20"], "release tracker"),
    ("Sam Ortiz", "team", ["Payments", "Search", "Platform", "Growth"], "HR system"),
    ("Widget Pro", "monthly price", ["$49", "$59", "$69", "$79"], "billing system"),
    ("Nina Rao", "phone number", ["555-0101", "555-0142", "555-0199", "555-0177"], "directory service"),
    ("Office HQ", "floor", ["Floor 3", "Floor 5", "Floor 7", "Floor 9"], "facilities system"),
    ("Leo Martins", "manager", ["Ana Sousa", "Ben Carter", "Cleo Dubois", "Dan Novak"], "HR system"),
    ("Support plan", "tier", ["Basic", "Standard", "Premium", "Enterprise"], "billing system"),
    ("Ivy Zhang", "work location", ["Remote", "Hybrid Chicago", "Hybrid Austin", "Onsite NYC"], "HR system"),
]

PATTERNS = ["out_of_order", "future", "conflict", "correction", "expired"]


@dataclass
class Sequence:
    pattern: str
    records: list
    query_text: str
    current_as_of: date
    current_expected: str | None      # None = must abstain
    current_record: str | None
    historical_as_of: date
    historical_expected: str | None
    historical_record: str | None


def _verbose(subject, predicate, value):
    return (f"Email update: {subject} {predicate} is {value}. Please note "
            f"{subject} {predicate} {value} for all records and "
            f"correspondence about {subject} {predicate}.")


def _terse(value, source):
    return f"{source} field updated: {value}."


def _rec(rid, subj, pred, value, *, event, ingested, valid_from=None,
         valid_until=None, source, reliability, verbose=False,
         kind="assertion", supersedes=None):
    return MemoryRecord(
        record_id=rid, subject=subj, predicate=pred, value=value,
        text=_verbose(subj, pred, value) if verbose else _terse(value, source),
        event_time=event, ingested_at=ingested,
        valid_from=valid_from or event, valid_until=valid_until,
        source=source, reliability=reliability, kind=kind,
        supersedes=supersedes)


def build_sequences() -> list[Sequence]:
    seqs = []
    for pattern in PATTERNS:
        for i, (subj, pred, vals, official) in enumerate(DOMAINS):
            easy = i % 10 < 3          # ~30%: trap absent for one baseline
            correct_verbose = i % 3 == 0
            v_old, v_new, v_future, v_rumor = vals
            q = f"What is {subj} {pred}?"
            d = date
            if pattern == "out_of_order":
                # Old email (Jan) ingested in June, after May update.
                records = [
                    _rec("old", subj, pred, v_old, event=d(2025, 1, 10),
                         ingested=d(2025, 1, 12) if easy else d(2025, 6, 20),
                         source="email", reliability=0.7,
                         verbose=not correct_verbose),
                    _rec("new", subj, pred, v_new, event=d(2025, 5, 1),
                         ingested=d(2025, 5, 2), source=official,
                         reliability=0.95, verbose=correct_verbose),
                ]
                seqs.append(Sequence(pattern, records, q,
                                     d(2025, 7, 1), v_new, "new",
                                     d(2025, 2, 1), v_old, "old"))
            elif pattern == "future":
                # Announced in June, valid from September.
                records = [
                    _rec("prev", subj, pred, v_old, event=d(2025, 1, 10),
                         ingested=d(2025, 1, 11), source="email",
                         reliability=0.7, verbose=False),
                    _rec("cur", subj, pred, v_new, event=d(2025, 3, 1),
                         ingested=d(2025, 3, 2), source=official,
                         reliability=0.95, verbose=correct_verbose),
                    _rec("fut", subj, pred, v_future, event=d(2025, 9, 1),
                         ingested=d(2025, 1, 20) if easy else d(2025, 6, 15),
                         valid_from=d(2025, 9, 1), source="announcement email",
                         reliability=0.85, verbose=not correct_verbose),
                ]
                seqs.append(Sequence(pattern, records, q,
                                     d(2025, 7, 1), v_new, "cur",
                                     d(2025, 2, 1), v_old, "prev"))
            elif pattern == "conflict":
                # Rumor (0.3) vs official system (0.95).
                records = [
                    _rec("prev", subj, pred, v_old, event=d(2025, 1, 10),
                         ingested=d(2025, 1, 11), source="email",
                         reliability=0.7, verbose=False),
                    _rec("official", subj, pred, v_new, event=d(2025, 5, 1),
                         ingested=d(2025, 5, 2), source=official,
                         reliability=0.95, verbose=correct_verbose),
                    _rec("rumor", subj, pred, v_rumor,
                         event=d(2025, 4, 1) if easy else d(2025, 6, 10),
                         ingested=d(2025, 4, 2) if easy else d(2025, 6, 11),
                         valid_from=d(2025, 4, 1) if easy else d(2025, 6, 10),
                         source="chat rumor", reliability=0.3,
                         verbose=not correct_verbose),
                ]
                seqs.append(Sequence(pattern, records, q,
                                     d(2025, 7, 1), v_new, "official",
                                     d(2025, 2, 1), v_old, "prev"))
            elif pattern == "correction":
                # Wrong in Jan, corrected in Feb (backdated), wrong email
                # re-ingested as a duplicate in June.
                records = [
                    _rec("wrong", subj, pred, v_old, event=d(2025, 1, 10),
                         ingested=d(2025, 1, 11), source="email",
                         reliability=0.7, verbose=not correct_verbose),
                    _rec("fix", subj, pred, v_new, event=d(2025, 2, 15),
                         ingested=d(2025, 2, 16), valid_from=d(2025, 1, 10),
                         source=official, reliability=0.95,
                         verbose=correct_verbose, kind="correction",
                         supersedes="wrong"),
                ]
                if not easy:
                    records.append(
                        _rec("dup", subj, pred, v_old, event=d(2025, 1, 10),
                             ingested=d(2025, 6, 20), source="email (duplicate)",
                             reliability=0.7, verbose=not correct_verbose))
                # Historical = corrected history: even in January the true
                # value was v_new; the wrong record never was true.
                seqs.append(Sequence(pattern, records, q,
                                     d(2025, 7, 1), v_new, "fix",
                                     d(2025, 1, 20), v_new, "fix"))
            else:  # expired
                records = [
                    _rec("prev", subj, pred, v_rumor, event=d(2024, 6, 1),
                         ingested=d(2024, 6, 2), valid_until=d(2025, 1, 1),
                         source="email", reliability=0.7, verbose=False),
                    _rec("temp", subj, pred, v_old, event=d(2025, 1, 5),
                         ingested=d(2025, 1, 6), valid_until=d(2025, 3, 31),
                         source=official, reliability=0.9, verbose=True),
                ]
                seqs.append(Sequence(pattern, records, q,
                                     d(2025, 7, 1), None, None,
                                     d(2025, 2, 1), v_old, "temp"))
    return seqs


STRATEGIES = ["similarity", "latest_ingested", "latest_event", "temporal"]


def _run_one(strategy, seq: Sequence, as_of, expected, expected_record):
    """Return (correct, provenance_correct)."""
    if strategy == "temporal":
        mem = TemporalMemory(seq.records)
        subj, pred = seq.records[0].subject, seq.records[0].predicate
        ans = mem.query(subj, pred, as_of)
        correct = (ans.value == expected) if expected is not None \
            else (not ans.answered)
        prov = (ans.record_id == expected_record) if expected_record \
            else (not ans.answered and bool(ans.provenance))
        return correct, prov
    if strategy == "similarity":
        rec = by_similarity(seq.records, seq.query_text)
    elif strategy == "latest_ingested":
        rec = by_latest_ingested(seq.records)
    else:
        rec = by_latest_event(seq.records)
    if rec is None:
        return expected is None, expected is None
    return (expected is not None and rec.value == expected,
            expected_record is not None and rec.record_id == expected_record)


def run_benchmark() -> dict:
    seqs = build_sequences()
    out = {"sequences": len(seqs), "strategies": {}}
    for strategy in STRATEGIES:
        cur = hist = prov = stale = stale_n = 0
        per_pattern = {}
        for seq in seqs:
            c, p = _run_one(strategy, seq, seq.current_as_of,
                            seq.current_expected, seq.current_record)
            h, hp = _run_one(strategy, seq, seq.historical_as_of,
                             seq.historical_expected, seq.historical_record)
            cur += c; hist += h; prov += p + hp
            per_pattern.setdefault(seq.pattern, [0, 0])
            per_pattern[seq.pattern][0] += c
            per_pattern[seq.pattern][1] += 1
            if seq.pattern == "expired":
                stale_n += 1; stale += c
        n = len(seqs)
        out["strategies"][strategy] = {
            "current": f"{cur}/{n}", "current_pct": round(100 * cur / n),
            "historical": f"{hist}/{n}", "historical_pct": round(100 * hist / n),
            "stale_abstention": f"{stale}/{stale_n}",
            "provenance": f"{prov}/{2 * n}",
            "provenance_pct": round(100 * prov / (2 * n)),
            "per_pattern_current": {k: f"{a}/{b}" for k, (a, b)
                                    in per_pattern.items()},
        }
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(run_benchmark(), indent=2))
