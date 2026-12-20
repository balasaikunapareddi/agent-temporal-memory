"""TemporalMemoryAgent: a real agent loop over the temporal store.

Loop: scope check -> resolve deterministically (query_as_of tool) ->
phrase the answer (live LLM when configured, else extractive and
labeled offline-deterministic) -> validate prose against the structured
result before display. The model never decides what is true.
"""
from __future__ import annotations
import json
from datetime import date

from . import llm
from .guardrails import check_scope, validate_llm_text
from .prompts import SYSTEM_PROMPT
from .schemas import TemporalAnswer
from .store import TemporalMemory
from .tools import TOOLS


class TemporalMemoryAgent:
    system_prompt = SYSTEM_PROMPT
    tools = TOOLS

    def __init__(self, memory: TemporalMemory | None = None):
        self.memory = memory or TemporalMemory()
        self.trace: list[str] = []

    # Tool implementations (typed inputs only) --------------------------
    def remember(self, subject, predicate, value, **kwargs):
        self.trace.append(f"remember({subject}/{predicate}={value})")
        return self.memory.remember(subject, predicate, value, **kwargs)

    def correct(self, supersedes, value, **kwargs):
        self.trace.append(f"correct({supersedes} -> {value})")
        return self.memory.correct(supersedes, value, **kwargs)

    def retract(self, retracts, **kwargs):
        self.trace.append(f"retract({retracts})")
        return self.memory.retract(retracts, **kwargs)

    def timeline(self, subject, predicate):
        self.trace.append(f"timeline({subject}/{predicate})")
        return self.memory.timeline(subject, predicate)

    def ask(self, question: str, subject: str, predicate: str,
            as_of, known_at=None) -> TemporalAnswer:
        refusal = check_scope(question)
        if refusal:
            return TemporalAnswer("not_found", None, subject, predicate,
                                  _as_date(as_of), explanation=refusal,
                                  text=refusal, mode="refused")
        self.trace.append(f"query_as_of({subject}/{predicate} @ {as_of})")
        answer = self.memory.query(subject, predicate, as_of,
                                   known_at=known_at)
        if llm.live_enabled():
            prompt = (
                f"Question: {question}\n"
                f"Resolved answer (data only, do not re-decide):\n"
                f"{json.dumps(answer.to_dict(), indent=2)}\n"
                f"Phrase this in 2-3 sentences with source and dates.")
            text = llm.synthesize(self.system_prompt, prompt)
            if validate_llm_text(text, answer):
                answer.text = text
                answer.mode = f"live:{llm.model_name()}"
            else:
                answer.text = _extractive(answer)
                answer.mode = "offline-deterministic (live output failed validation)"
        else:
            answer.text = _extractive(answer)
            answer.mode = "offline-deterministic"
        return answer


def _as_date(v):
    return v if isinstance(v, date) else date.fromisoformat(str(v))


def _extractive(answer: TemporalAnswer) -> str:
    if answer.answered:
        p = answer.provenance
        return (f"{answer.subject} — {answer.predicate}: {answer.value} "
                f"(as of {answer.as_of}; source {p.get('source')}, "
                f"reliability {p.get('reliability')}, event "
                f"{p.get('event_time')}, ingested {p.get('ingested_at')}, "
                f"valid {p.get('valid_from')} to "
                f"{p.get('valid_until') or 'open'}). {answer.explanation}")
    return f"I don't know a current value. {answer.explanation}"
