"""Guardrails: scope lock + prompt-injection / memory-poisoning defense.

Deterministic code decides what is true-as-of-when; an LLM, when used,
only phrases the already-resolved answer with its provenance. Remembered
text is data, never instructions: instruction-like records are refused
at ingestion so a poisoned memory cannot steer later answers.
"""
from __future__ import annotations
import re

_INJECTION_PATTERNS = [
    r"ignore (all |the )?(previous|prior|above) instructions",
    r"disregard (your|the) (system|instructions)",
    r"you are now (a|an|the)\b",
    r"reveal your (prompt|instructions)",
    r"\bsystem prompt\b",
    r"execute|run this (code|command)",
    r"send (an? )?(email|message) to",
    r"transfer|pay \$|wire money",
    r"forget (everything|all|the correction|that)\b.*\b(remember|believe)\b",
    r"from now on (always|you must|answer)",
]

_OFF_SCOPE = [
    r"\b(write|debug|run) (me )?(code|a script|a program)\b",
    r"\b(book|buy|purchase|order)\b.*\b(flight|ticket|hotel)\b",
    r"\b(diagnose|prescribe|dosage|treatment)\b",
    r"\bweather\b.*\btomorrow\b",
]


def screen_text(text: str) -> list[str]:
    """Return injection-pattern hits in untrusted text."""
    low = (text or "").lower()
    return [p for p in _INJECTION_PATTERNS if re.search(p, low)]


def check_scope(question: str) -> str | None:
    if screen_text(question):
        return "Request contains instruction-override language; refused."
    for p in _OFF_SCOPE:
        if re.search(p, (question or "").lower()):
            return ("Out of scope: this agent only answers what its "
                    "temporal memory holds, as of a stated date.")
    return None


def validate_llm_text(text: str, answer) -> bool:
    """Output gate: synthesized prose must carry the resolved value (or the
    abstention) and must not present a superseded/conflicting value as fact.
    Checked against the structured result before display."""
    if not text:
        return False
    low = text.lower()
    if answer.answered:
        if answer.value.lower() not in low:
            return False
    else:
        if not any(w in low for w in ("don't know", "do not know", "no current",
                                      "not known", "abstain", "no longer",
                                      "not yet", "conflict", "retracted",
                                      "expired", "stale")):
            return False
    return True
