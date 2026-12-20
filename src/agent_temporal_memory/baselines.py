"""The three naive memory strategies this project is measured against.

All four strategies receive exactly the same records. The baselines are
defined by what they ignore:
- vector similarity: TF-IDF cosine over record text (a stand-in for
  embedding retrieval); ignores every timestamp and the source.
- latest-ingested:   max ingested_at; an old email arriving today wins.
- latest-event:      max event_time; a future-dated fact wins today.
None of them can abstain, answer historically, or explain provenance
beyond "this record scored highest / arrived last".
"""
from __future__ import annotations
import math
import re
from collections import Counter

_STOP = {"what", "is", "the", "a", "an", "of", "for", "as", "at", "to"}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower())
            if t not in _STOP]


def _facts(records):
    return [r for r in records if r.kind != "retraction"]


def by_similarity(records, query_text: str):
    facts = _facts(records)
    if not facts:
        return None
    docs = [_tokens(r.text) for r in facts]
    n = len(docs)
    df = Counter()
    for d in docs:
        df.update(set(d))
    idf = {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}

    def vec(tokens):
        tf = Counter(tokens)
        v = {t: (1 + math.log(c)) * idf.get(t, 1.0) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    q = vec(_tokens(query_text))
    scored = [(sum(q.get(t, 0) * w for t, w in vec(d).items()), r)
              for d, r in zip(docs, facts)]
    scored.sort(key=lambda sr: sr[0], reverse=True)
    return scored[0][1]


def by_latest_ingested(records):
    facts = _facts(records)
    return max(facts, key=lambda r: (r.ingested_at, r.event_time)) if facts else None


def by_latest_event(records):
    facts = _facts(records)
    return max(facts, key=lambda r: (r.event_time, r.ingested_at)) if facts else None
